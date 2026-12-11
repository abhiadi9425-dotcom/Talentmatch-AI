import os
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from secrets import token_urlsafe
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import insert

from app.auth import SESSION_COOKIE
from app.main import app
from app.passwords import hash_password
from app.schema import recruiters
from pdf_fixtures import add_text_page, mixed_pdf
from postgres_test_support import DATABASE_ENV, isolated_database

TEST_DATABASE_URL = os.getenv(DATABASE_ENV)
WRITE = {"X-TalentMatch-Request": "1"}
DASHBOARD = "/api/dashboard"
DOCUMENTS = {
    "resume_text": "Built RESTful endpoints with Python and Postgres. Still learning Docker.",
    "job_description": "Build REST APIs with Python, PostgreSQL, and Docker.",
}


class PublicMVPAPITests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"DATABASE_URL": ""}))
        self.client = self.enterContext(TestClient(app))

    def test_signed_out_preview_and_native_pdf_extraction(self):
        preview = self.client.post("/api/matches/preview", json=DOCUMENTS)
        self.assertEqual(preview.status_code, 200)
        result = preview.json()
        self.assertEqual(result["score"], 0.75)
        self.assertEqual(
            [(item["skill"], item["match_type"]) for item in result["skills"] if item["skill"] == "Docker"],
            [("Docker", "missing")],
        )
        unscored = self.client.post("/api/matches/preview", json={**DOCUMENTS, "job_description": "Welcome!"})
        self.assertEqual(unscored.status_code, 200)
        self.assertIsNone(unscored.json()["score"])
        pdf = PdfWriter()
        add_text_page(pdf)
        self.assertEqual(self.extract(pdf).json()["text"], "Native resume page - Python")

    def extract(self, pdf):
        buffer = BytesIO()
        pdf.write(buffer)
        return self.client.post(
            "/api/resumes/extract", content=buffer.getvalue(), headers={"Content-Type": "application/pdf"},
        )

    def test_page_number_only_pdf_has_no_readable_resume_text(self):
        pdf = PdfWriter()
        add_text_page(pdf, b"123")
        response = self.extract(pdf)
        self.assertEqual(response.status_code, 422)
        self.assertIn("No readable text", response.json()["detail"])

    def test_pdf_rejects_size_page_and_extracted_text_limits(self):
        response = self.client.post(
            "/api/resumes/extract", content=b"x" * (5 * 1024 * 1024 + 1),
            headers={"Content-Type": "application/pdf"},
        )
        self.assertEqual(response.status_code, 413)
        self.assertIn("5 MiB", response.json()["detail"])

        too_many_pages = PdfWriter()
        for _ in range(11):
            add_text_page(too_many_pages)
        response = self.extract(too_many_pages)
        self.assertEqual(response.status_code, 413)
        self.assertIn("10-page", response.json()["detail"])

        too_much_text = PdfWriter()
        add_text_page(too_much_text, b"Python " * 3_000)
        response = self.extract(too_much_text)
        self.assertEqual(response.status_code, 413)
        self.assertIn("20,000 characters", response.json()["detail"])

    def test_low_memory_profile_keeps_native_text_and_skips_models(self):
        with patch.dict(os.environ, {"TALENTMATCH_LOW_MEMORY": "1"}):
            response = self.client.post(
                "/api/resumes/extract", content=mixed_pdf().getvalue(),
                headers={"Content-Type": "application/pdf"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["text"], "Native resume page - Python")
            self.assertEqual(response.json()["unreadable_pages"], [2, 3])
            preview = self.client.post("/api/matches/preview", json={**DOCUMENTS, "method": "embedding"})
            self.assertEqual(preview.status_code, 503)

    def test_health_and_readiness_are_independent(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/ready").status_code, 503)


@skipUnless(TEST_DATABASE_URL, f"Set {DATABASE_ENV} for PostgreSQL integration tests")
class RecruiterMVPAPITests(TestCase):
    def setUp(self):
        url, engine = self.enterContext(isolated_database(TEST_DATABASE_URL))
        username, password = "mvp-synthetic-recruiter", token_urlsafe(24)
        with engine.begin() as connection:
            connection.execute(insert(recruiters).values(username=username, password_hash=hash_password(password)))
        self.enterContext(patch.dict(os.environ, {
            "DATABASE_URL": url.render_as_string(hide_password=False),
            "TALENTMATCH_SECURE_COOKIE": "0",
        }))
        self.client = self.enterContext(TestClient(app))
        self.credentials = {"username": username, "password": password}

    def sign_in(self):
        response = self.client.post("/api/auth/sign-in", json=self.credentials, headers=WRITE)
        self.assertEqual(response.status_code, 200)

    def review_payload(self):
        response = self.client.post("/api/matches/preview", json=DOCUMENTS)
        self.assertEqual(response.status_code, 200)
        return {
            **DOCUMENTS, "review_id": str(uuid4()), "preview": response.json(), "confirmed": True,
            "candidate_name": "Synthetic Candidate", "job_title": "Synthetic Engineer", "review_note": "Reviewed evidence",
        }

    def save_review(self, payload):
        return self.client.post("/api/reviews", headers=WRITE, json=payload)

    def items(self, resource):
        response = self.client.get(f"{DASHBOARD}/{resource}")
        self.assertEqual(response.status_code, 200)
        return response.json()["items"]

    def test_sign_out_revokes_session_and_saved_records_require_sign_in(self):
        self.assertEqual(self.client.get("/ready").status_code, 200)
        payload = self.review_payload()
        for resource in ("candidates", "jobs", "reviews", "applications", "applications/stage-counts"):
            self.assertEqual(self.client.get(f"{DASHBOARD}/{resource}").status_code, 401)
        self.assertEqual(self.save_review(payload).status_code, 401)
        self.sign_in()
        token = self.client.cookies[SESSION_COOKIE]
        self.assertEqual(self.client.get("/api/auth/session").status_code, 200)
        self.assertEqual(self.client.post("/api/reviews", json=payload).status_code, 403)
        self.assertEqual(self.client.post("/api/auth/sign-out", headers=WRITE).status_code, 204)
        self.assertNotIn(SESSION_COOKIE, self.client.cookies)
        response = self.client.get("/api/auth/session", headers={"Cookie": f"{SESSION_COOKIE}={token}"})
        self.assertEqual(response.status_code, 401)

    def test_review_retries_keep_one_record_and_reuse_preserves_both_snapshots(self):
        self.sign_in()
        payload = self.review_payload()
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(self.save_review, [payload, payload]))
        self.assertEqual([response.status_code for response in responses], [200, 200])
        saved = responses[0].json()
        self.assertEqual(responses[1].json(), saved)
        self.assertEqual(self.save_review({**payload, "review_note": "Different input"}).status_code, 409)
        self.assertEqual(len(self.items("reviews")), 1)

        reuse = {key: value for key, value in payload.items() if key not in {"candidate_name", "job_title"}}
        reuse.update(
            review_id=str(uuid4()), review_note="Second review",
            candidate_id=saved["candidate_id"], job_id=saved["job_id"],
        )
        self.assertEqual(self.save_review(reuse).status_code, 200)
        self.assertEqual(len(self.items("candidates")), 1)
        self.assertEqual(len(self.items("jobs")), 1)
        self.assertEqual({row["review_id"] for row in self.items("reviews")}, {payload["review_id"], reuse["review_id"]})
        stored = self.client.get(f"{DASHBOARD}/reviews/{payload['review_id']}")
        self.assertEqual(stored.status_code, 200)
        self.assertEqual(stored.json(), saved)
        self.assertEqual(saved["review_note"], payload["review_note"])
        self.assertEqual(saved["explanation"], payload["preview"])
        self.assertEqual(saved["scoring_version"], "contextual-v1")

    def test_rejects_invalid_text_or_changed_evidence_without_saving_records(self):
        self.sign_in()
        payload = self.review_payload()
        for field in ("candidate_name", "job_title", "review_note", "resume_text", "job_description"):
            with self.subTest(field=field):
                self.assertEqual(self.save_review({**payload, field: "Unsupported\x00text"}).status_code, 422)
        for resource in ("candidates", "jobs", "applications"):
            self.assertEqual(self.client.get(f"{DASHBOARD}/{resource}", params={"q": "\x00"}).status_code, 422)
        changed = {**payload["preview"], "score": 1}
        self.assertEqual(self.save_review({**payload, "preview": changed}).status_code, 409)
        for resource in ("candidates", "jobs", "reviews"):
            self.assertEqual(self.items(resource), [])
