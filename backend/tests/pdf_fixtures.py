"""Generate synthetic PDF resumes for backend and browser tests."""

from io import BytesIO
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

SCANNED_RESUME = "Synthetic resume\nBuilt Python services with FastAPI and PostgreSQL."


def scan_pdf(*pages: str) -> BytesIO:
    images = []
    for content in pages:
        image = Image.new("RGB", (1240, 1600), "white")
        ImageDraw.Draw(image).text(
            (80, 120), content, font=ImageFont.load_default(size=40), fill="black", spacing=16,
        )
        images.append(image)
    output = BytesIO()
    images[0].save(output, "PDF", resolution=144, save_all=True, append_images=images[1:])
    output.seek(0)
    return output


def add_text_page(writer: PdfWriter, content: bytes = b"Native resume page - Python") -> None:
    page = writer.add_blank_page(612, 792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
    })
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 20 Tf 50 700 Td (" + content + b") Tj ET")
    page.replace_contents(stream)


def mixed_pdf() -> BytesIO:
    writer = PdfWriter()
    add_text_page(writer)
    writer.append(scan_pdf("Scanned resume page\nBuilt FastAPI services on PostgreSQL.", ""))
    output = BytesIO()
    writer.write(output)
    output.seek(0)
    return output


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    for name, pdf in {
        "scanned-resume.pdf": scan_pdf(SCANNED_RESUME),
        "mixed-resume.pdf": mixed_pdf(),
        "blank-scan.pdf": scan_pdf(""),
    }.items():
        with (directory / name).open("xb") as file:
            file.write(pdf.getvalue())
