from io import BytesIO
from os import getenv
from zlib import error as ZlibError

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from pypdfium2 import PdfiumError
from starlette.concurrency import run_in_threadpool

from app.matching import MAX_DOCUMENT_CHARS
from app.resume_ocr import OCRUnavailable, recognize_pages

router = APIRouter()
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 10


class ExtractedResume(BaseModel):
    text: str
    page_count: int
    ocr_page_count: int
    unreadable_pages: list[int]


def extract_pdf(buffer: BytesIO) -> ExtractedResume:
    buffer.seek(0)
    if buffer.read(5) != b"%PDF-":
        raise HTTPException(status_code=422, detail="The file is not a PDF.")
    buffer.seek(0)

    try:
        document = PdfReader(buffer, strict=True)
        if document.is_encrypted:
            raise HTTPException(status_code=422, detail="Upload a PDF without password protection.")

        page_count = len(document.pages)
        if page_count > MAX_PDF_PAGES:
            raise HTTPException(status_code=413, detail="The PDF exceeds the 10-page limit.")

        pages = [page.extract_text().replace("\x00", "").strip() for page in document.pages]
    except (PyPdfError, ValueError, TypeError, KeyError, IndexError, ZlibError, RecursionError):
        raise HTTPException(status_code=422, detail="This PDF could not be read.") from None

    # A page number by itself is not enough to treat a page as text-based.
    scan_indexes = [i for i, page in enumerate(pages) if not any(char.isalpha() for char in page)]
    ocr_page_count = 0
    unreadable_pages = []
    if scan_indexes and getenv("TALENTMATCH_LOW_MEMORY") == "1":
        if len(scan_indexes) == page_count:
            raise HTTPException(
                status_code=422,
                detail="This deployment extracts selectable PDF text. Paste the resume text for scanned PDFs.",
            )
        for index in scan_indexes:
            pages[index] = ""
            unreadable_pages.append(index + 1)
    elif scan_indexes:
        try:
            recognized = recognize_pages(buffer, scan_indexes)
        except (PdfiumError, ValueError, IndexError):
            raise HTTPException(status_code=422, detail="A scanned PDF page could not be rendered.") from None
        except OCRUnavailable:
            raise HTTPException(status_code=503, detail="OCR is unavailable. Try again or paste the resume text.") from None
        for index in scan_indexes:
            text = recognized.get(index, "").replace("\x00", "").strip()
            if any(char.isalpha() for char in text):
                pages[index] = text
                ocr_page_count += 1
            else:
                pages[index] = ""
                unreadable_pages.append(index + 1)

    text = "\n\n".join(page for page in pages if page)
    if not text:
        raise HTTPException(
            status_code=422,
            detail="No readable text found. Try a clearer scan or paste the resume text.",
        )
    if len(text) > MAX_DOCUMENT_CHARS:
        raise HTTPException(status_code=413, detail="Extracted resume text exceeds 20,000 characters.")
    return ExtractedResume(
        text=text, page_count=page_count, ocr_page_count=ocr_page_count, unreadable_pages=unreadable_pages,
    )


@router.post(
    "/api/resumes/extract",
    response_model=ExtractedResume,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
        },
    },
)
async def upload_resume(request: Request) -> ExtractedResume:
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/pdf":
        raise HTTPException(status_code=415, detail="Upload a PDF file.")

    with BytesIO() as buffer:
        async for chunk in request.stream():
            if buffer.tell() + len(chunk) > MAX_PDF_BYTES:
                raise HTTPException(status_code=413, detail="The PDF exceeds the 5 MiB limit.")
            buffer.write(chunk)
        return await run_in_threadpool(extract_pdf, buffer)
