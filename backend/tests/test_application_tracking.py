import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from secrets import token_urlsafe
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import insert

from app.main import app
from app.passwords import hash_password
from app.schema import recruiters
from postgres_test_support import DATABASE_ENV, isolated_database

TEST_DATABASE_URL = os.getenv(DATABASE_ENV)
APPLICATIONS = "/api/dashboard/applications"
HEADERS = {"X-TalentMatch-Request": "1"}
USERNAME = "synthetic-recruiter"
DOCUMENTS = {
    "resume_text": "Built Python and FastAPI services backed by PostgreSQL.",
    "job_description": "Seeking experience with Python, FastAPI and PostgreSQL.",
}


@skipUnless(TEST_DATABASE_URL, f"Set {DATABASE_ENV} for PostgreSQL integration tests")
class ApplicationTrackingTests(TestCase):
    def setUp(self):
        url, engine = self.enterContext(isolated_database(TEST_DATABASE_URL))
        password = token_urlsafe(24)
        with engine.begin() as connection:
            connection.execute(insert(recruiters).values(
                username=USERNAME, password_hash=hash_password(password),
            ))
        self.enterContext(patch.dict(os.environ, {
            "DATABASE_URL": url.render_as_string(hide_password=False),
            "TALENTMATCH_SECURE_COOKIE": "0",
        }))
        self.client = self.enterContext(TestClient(app, headers=HEADERS))
        response = self.client.post("/api/auth/sign-in", json={"username": USERNAME, "password": password})
        self.assertEqual(response.status_code, 200)

    def success(self, response):
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def save_review(self, **selection):
        preview = self.success(self.client.post("/api/matches/preview", json=DOCUMENTS))
        return self.success(self.client.post("/api/reviews", json={
            **DOCUMENTS, **selection, "preview": preview, "review_id": str(uuid4()), "confirmed": True,
        }))

    def first_review(self):
        return self.save_review(candidate_name="Synthetic Candidate", job_title="Synthetic API Engineer")

    def track(self, review_id):
        return self.success(self.client.post(f"{APPLICATIONS}/from-review/{review_id}"))

    def move(self, application_id, stage, revision):
        return self.client.patch(f"{APPLICATIONS}/{application_id}/stage", json={
            "stage": stage, "expected_revision": revision,
        })

    def test_stage_counts_include_empty_stages_and_follow_current_stage(self):
        path = f"{APPLICATIONS}/stage-counts"
        signed_out = TestClient(app)
        self.addCleanup(signed_out.close)
        self.assertEqual(signed_out.get(path).status_code, 401)

        empty = {"applied": 0, "screening": 0, "interview": 0, "offer": 0, "hired": 0, "rejected": 0}
        self.assertEqual(self.success(self.client.get(path)), empty)
        review = self.first_review()
        first = self.track(review["review_id"])
        repeat = self.save_review(candidate_id=review["candidate_id"], job_id=review["job_id"])
        self.assertEqual(self.track(repeat["review_id"])["id"], first["id"])
        second = self.save_review(candidate_name="Synthetic Second Candidate", job_title="Synthetic Engineer")
        self.track(second["review_id"])
        self.assertEqual(self.success(self.client.get(path)), dict(empty, applied=2))

        self.success(self.move(first["id"], "screening", 1))
        self.assertEqual(self.success(self.client.get(path)), dict(empty, applied=1, screening=1))
        self.success(self.move(first["id"], "interview", 2))
        self.assertEqual(self.success(self.client.get(path)), dict(empty, applied=1, interview=1))

    def test_stage_changes_persist_with_attributed_history_and_filter(self):
        review = self.first_review()
        application = self.track(review["review_id"])
        self.assertEqual((application["stage"], application["revision"]), ("applied", 1))
        application_id = application["id"]
        self.success(self.move(application_id, "screening", 1))
        updated = self.success(self.move(application_id, "interview", 2))
        self.assertEqual(updated, self.success(self.client.get(f"{APPLICATIONS}/{application_id}")))
        self.assertEqual((updated["stage"], updated["revision"]), ("interview", 3))
        history = updated["history"]
        self.assertEqual(
            [(event["stage"], event["revision"], event["recruiter"]) for event in history],
            [("interview", 3, USERNAME), ("screening", 2, USERNAME), ("applied", 1, USERNAME)],
        )
        timestamps = [datetime.fromisoformat(event["changed_at"]) for event in history]
        self.assertEqual(timestamps, sorted(timestamps, reverse=True))
        matching = self.success(self.client.get(APPLICATIONS, params={"stage": "interview"}))
        self.assertEqual([item["id"] for item in matching["items"]], [application_id])
        missing = self.success(self.client.get(APPLICATIONS, params={"stage": "applied"}))
        self.assertEqual(missing["items"], [])

    def test_stage_notes_are_optional_validated_and_bound_to_a_revision(self):
        application_id = self.track(self.first_review()["review_id"])["id"]
        path = f"{APPLICATIONS}/{application_id}"

        def change(stage, expected_revision, note):
            return self.client.patch(f"{path}/stage", json={
                "stage": stage, "expected_revision": expected_revision, "note": note,
            })

        self.assertEqual(change("screening", 1, "x" * 2_001).status_code, 422)
        self.assertEqual(change("screening", 1, "invalid\x00text").status_code, 422)
        note = "Synthetic screening complete.\nSchedule an interview."
        screened = self.success(change("screening", 1, f"  {note}  "))
        self.assertEqual(screened["history"][0]["note"], note)
        self.assertEqual(change("interview", 1, "Stale draft").status_code, 409)
        self.assertEqual(self.success(change("screening", 2, "Same-stage retry")), screened)
        self.success(change("interview", 2, "  \n  "))
        self.success(self.move(application_id, "offer", 3))

        saved = self.success(self.client.get(path))
        self.assertEqual(
            [(event["stage"], event["note"]) for event in saved["history"]],
            [("offer", None), ("interview", None), ("screening", note), ("applied", None)],
        )

    def test_searches_candidate_or_job_with_stage_and_pagination(self):
        review_a = self.save_review(candidate_name="Synthetic Ada_100%", job_title="Data Engineer")
        review_b = self.save_review(candidate_name="Synthetic Grace", job_title="Ada Platform Engineer")
        review_c = self.save_review(candidate_name="Synthetic Linus", job_title="Ada Data Analyst")
        app_a, app_b, app_c = [self.track(review["review_id"]) for review in (review_a, review_b, review_c)]
        for application in (app_a, app_b):
            self.success(self.move(application["id"], "screening", 1))

        def search(**params):
            page = self.success(self.client.get(APPLICATIONS, params=params))
            return [item["id"] for item in page["items"]], page["has_more"]

        self.assertEqual(search(q="  aDA  "), ([app_c["id"], app_b["id"], app_a["id"]], False))
        self.assertEqual(search(q="_100%"), ([app_a["id"]], False))
        self.assertEqual(search(q="%_"), ([], False))
        self.assertEqual(search(q="platform", stage="applied"), ([], False))
        self.assertEqual(search(q="ada", stage="screening", limit=1), ([app_b["id"]], True))
        self.assertEqual(search(q="ada", stage="screening", limit=1, offset=1), ([app_a["id"]], False))
        self.assertEqual(search(q="  ", stage="applied"), ([app_c["id"]], False))

    def test_concurrent_tracking_from_distinct_reviews_creates_one_application(self):
        first = self.first_review()
        second = self.save_review(candidate_id=first["candidate_id"], job_id=first["job_id"])
        self.assertNotEqual(first["review_id"], second["review_id"])
        with ThreadPoolExecutor(max_workers=2) as executor:
            applications = list(executor.map(self.track, [first["review_id"], second["review_id"]]))
        self.assertEqual(applications[0], applications[1])
        application_id = applications[0]["id"]
        saved = self.success(self.client.get(APPLICATIONS))
        self.assertEqual([item["id"] for item in saved["items"]], [application_id])
        detail = self.success(self.client.get(f"{APPLICATIONS}/{application_id}"))
        self.assertEqual([(event["stage"], event["revision"]) for event in detail["history"]], [("applied", 1)])

    def test_conflicting_updates_and_same_stage_retry_do_not_add_history(self):
        application_id = self.track(self.first_review()["review_id"])["id"]
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(lambda stage: self.move(application_id, stage, 1), ["screening", "interview"]))
        self.assertCountEqual([response.status_code for response in responses], [200, 409])
        winner = next(response.json() for response in responses if response.status_code == 200)
        self.assertEqual(winner["revision"], 2)
        self.assertEqual([event["stage"] for event in winner["history"]], [winner["stage"], "applied"])
        self.assertEqual(self.success(self.move(application_id, winner["stage"], 2)), winner)
        self.assertEqual(self.success(self.client.get(f"{APPLICATIONS}/{application_id}")), winner)
