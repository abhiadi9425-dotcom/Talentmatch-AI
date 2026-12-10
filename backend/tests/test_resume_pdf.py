from io import BytesIO
from math import ceil
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException
from pdf_fixtures import SCANNED_RESUME, add_text_page, mixed_pdf, scan_pdf
from pypdf import PdfReader, PdfWriter

from app.matching import MatchInput, score_match
from app.resume_ocr import MAX_PIXELS, MAX_SIDE, _render_scale
from app.resume_pdf import extract_pdf


class ResumePDFTests(TestCase):
    def test_image_only_resume_can_be_matched(self):
        pdf = scan_pdf(SCANNED_RESUME)
        self.assertFalse(PdfReader(pdf).pages[0].extract_text().strip())
        resume = extract_pdf(pdf)
        self.assertEqual((resume.page_count, resume.ocr_page_count, resume.unreadable_pages), (1, 1, []))
        match = score_match(MatchInput(resume_text=resume.text, job_description="Python, FastAPI, PostgreSQL, Docker."))
        self.assertEqual(match.score, 0.75)

    def test_mixed_pdf_preserves_order_and_reports_the_blank_page(self):
        result = extract_pdf(mixed_pdf())
        self.assertEqual((result.page_count, result.ocr_page_count, result.unreadable_pages), (3, 1, [3]))
        self.assertLess(result.text.index("Native resume page"), result.text.index("Scanned resume page"))
        self.assertEqual(result.text.count("Native resume page"), 1)
        self.assertIn("PostgreSQL", result.text)

    def test_native_text_bypasses_ocr(self):
        writer = PdfWriter()
        add_text_page(writer)
        pdf = BytesIO()
        writer.write(pdf)
        with patch("app.resume_pdf.recognize_pages") as recognize:
            result = extract_pdf(pdf)
        recognize.assert_not_called()
        self.assertEqual(result.text, "Native resume page - Python")

    def test_blank_scan_has_a_clear_error(self):
        with self.assertRaises(HTTPException) as error:
            extract_pdf(scan_pdf(""))
        self.assertEqual(error.exception.status_code, 422)
        self.assertIn("No readable text", error.exception.detail)

    def test_large_page_raster_is_bounded(self):
        for width, height in [(12000, 8500), (14000, 25), (5000, 2500)]:
            scale = _render_scale(width, height)
            w, h = ceil(width * scale), ceil(height * scale)
            self.assertLessEqual(w * h, MAX_PIXELS)
            self.assertLessEqual(max(w, h), MAX_SIDE)
