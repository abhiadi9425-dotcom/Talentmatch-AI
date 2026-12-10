import os
import pty
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from secrets import token_hex, token_urlsafe
from threading import Event
from unittest import TestCase, skipUnless
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.auth import SESSION_COOKIE, verify_password
from app.auth_limits import LOGIN_ACCOUNT_LIMIT, LOGIN_ADDRESS_LIMIT, RESET_ADDRESS_LIMIT
from app.main import app
from app.passwords import hash_password, token_digest
from app.recruiter_recovery import issue_reset_code
from app.schema import auth_attempt_limits, metadata, recruiter_password_resets, recruiter_sessions, recruiters

TEST_DATABASE_URL = os.getenv("TALENTMATCH_AUTH_TEST_DATABASE_URL")
HEADERS = {"X-TalentMatch-Request": "1"}


@skipUnless(TEST_DATABASE_URL, "Set TALENTMATCH_AUTH_TEST_DATABASE_URL for PostgreSQL integration tests")
class RecruiterRecoveryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        url = make_url(TEST_DATABASE_URL).set(drivername="postgresql+psycopg")
        admin = create_engine(url)
        cls.addClassCleanup(admin.dispose)
        schema = f"talentmatch_auth_test_{token_hex(8)}"
        with admin.begin() as connection:
            connection.execute(CreateSchema(schema))

        def drop_schema():
            with admin.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))

        cls.addClassCleanup(drop_schema)
        cls.url = url.update_query_dict({"options": f"-c search_path={schema}"})
        cls.engine = create_engine(cls.url)
        cls.addClassCleanup(cls.engine.dispose)
        with cls.engine.connect() as connection:
            if connection.scalar(text("SELECT current_schema()")) != schema:
                raise RuntimeError("The authentication tests require an isolated schema.")
        metadata.create_all(cls.engine)

    def setUp(self):
        self.username = "synthetic-recruiter"
        self.password = token_urlsafe(24)
        self.new_password = token_urlsafe(24)
        with self.engine.begin() as connection:
            connection.execute(delete(auth_attempt_limits))
            connection.execute(delete(recruiters))
            self.recruiter_id = connection.execute(insert(recruiters).values(
                username=self.username, password_hash=hash_password(self.password),
            ).returning(recruiters.c.id)).scalar_one()
        self.enterContext(patch.dict(os.environ, {
            "DATABASE_URL": self.url.render_as_string(hide_password=False),
            "TALENTMATCH_SECURE_COOKIE": "0",
        }))
        self.client = self.enterContext(self.other_client())

    def other_client(self, address="192.0.2.1"):
        return TestClient(app, headers=HEADERS, client=(address, 12345))

    def sign_in(self, password, client=None, username=None):
        return (client or self.client).post("/api/auth/sign-in", json={
            "username": username or self.username, "password": password,
        })

    def reset(self, code, client=None, new_password=None):
        return (client or self.client).post("/api/auth/reset-password", json={
            "code": code, "new_password": new_password or self.new_password,
        })

    def test_account_limit_is_shared_across_addresses_and_concurrent_attempts(self):
        def invalid_login(index):
            return self.sign_in(token_urlsafe(24), self.other_client(f"192.0.2.{index + 2}")).status_code

        with ThreadPoolExecutor(max_workers=7) as executor:
            statuses = list(executor.map(invalid_login, range(LOGIN_ACCOUNT_LIMIT + 2)))
        self.assertEqual(statuses.count(401), LOGIN_ACCOUNT_LIMIT)
        self.assertEqual(statuses.count(429), 2)
        blocked = self.sign_in(self.password)
        self.assertEqual(blocked.status_code, 429)
        self.assertGreater(int(blocked.headers["Retry-After"]), 0)
        with self.engine.begin() as connection:
            connection.execute(auth_attempt_limits.update().where(
                auth_attempt_limits.c.bucket == token_digest(f"login-account:{self.username}"),
            ).values(expires_at=text("now() - interval '1 second'")))
        self.assertEqual(self.sign_in(self.password).status_code, 200)

    def test_address_limit_covers_many_unknown_usernames(self):
        for index in range(LOGIN_ADDRESS_LIMIT):
            response = self.sign_in(token_urlsafe(24), username=f"unknown-{index}")
            self.assertEqual(response.status_code, 401)
        self.assertEqual(self.sign_in(self.password).status_code, 429)
        self.assertEqual(self.sign_in(self.password, self.other_client("192.0.2.2")).status_code, 200)

    def test_reset_expiration_replacement_session_revocation_and_reuse(self):
        self.assertEqual(self.sign_in(self.password).status_code, 200)
        cookie = self.client.cookies.get(SESSION_COOKIE)
        previous = issue_reset_code(self.engine, self.username)
        expired = issue_reset_code(self.engine, self.username)
        self.assertEqual(self.reset(previous).status_code, 400)
        with self.engine.begin() as connection:
            connection.execute(recruiter_password_resets.update().values(
                expires_at=text("now() - interval '1 second'"),
            ))
        self.assertEqual(self.reset(expired).status_code, 400)

        current = issue_reset_code(self.engine, self.username)
        with self.engine.connect() as connection:
            self.assertEqual(connection.scalar(select(recruiter_password_resets.c.token_hash)), token_digest(current))
        for _ in range(LOGIN_ACCOUNT_LIMIT):
            self.assertEqual(self.sign_in(token_urlsafe(24)).status_code, 401)
        self.assertEqual(self.sign_in(self.password).status_code, 429)
        self.assertEqual(self.reset(current).status_code, 204)
        self.assertNotIn(SESSION_COOKIE, self.client.cookies)
        self.assertEqual(self.client.get("/api/auth/session").status_code, 401)
        self.assertEqual(self.other_client().get("/api/auth/session", headers={"Cookie": f"{SESSION_COOKIE}={cookie}"}).status_code, 401)
        self.assertEqual(self.reset(current).status_code, 400)
        self.assertEqual(self.sign_in(self.password).status_code, 401)
        self.assertEqual(self.sign_in(self.new_password).status_code, 200)

    def test_concurrent_reset_uses_code_once(self):
        code = issue_reset_code(self.engine, self.username)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(
                lambda address: self.reset(code, self.other_client(address)).status_code,
                ("192.0.2.2", "192.0.2.3"),
            ))
        self.assertCountEqual(outcomes, [204, 400])
        self.assertEqual(self.sign_in(self.new_password).status_code, 200)

    def test_operator_command_issues_only_to_a_terminal(self):
        command = [sys.executable, "-m", "app.issue_recruiter_reset", self.username]
        redirected = subprocess.run(command, capture_output=True, timeout=10)
        self.assertNotEqual(redirected.returncode, 0)
        self.assertEqual(redirected.stdout, b"")

        master, terminal = pty.openpty()
        try:
            result = subprocess.run(command, stdout=terminal, stderr=subprocess.DEVNULL, timeout=10)
            self.assertEqual(result.returncode, 0)
            output = os.read(master, 4096).decode()
        finally:
            os.close(terminal)
            os.close(master)
        code = re.search(r": ([A-Za-z0-9_-]{43})\r?\n", output)
        self.assertTrue(code is not None, "The terminal did not show a reset code")
        self.assertEqual(self.reset(code.group(1)).status_code, 204)

    def test_rejected_reset_does_not_echo_secrets_and_reset_has_its_own_limit(self):
        code = issue_reset_code(self.engine, self.username)
        wrong_length = token_urlsafe(27)
        malformed = self.reset(wrong_length)
        self.assertEqual(malformed.status_code, 422)
        self.assertFalse(wrong_length in malformed.text, "Reset validation echoed the code")
        self.assertFalse(self.new_password in malformed.text, "Reset validation echoed the password")
        csrf = TestClient(app).post("/api/auth/reset-password", json={"code": code, "new_password": self.new_password})
        self.assertEqual(csrf.status_code, 403)
        for _ in range(RESET_ADDRESS_LIMIT):
            invalid = self.reset(token_urlsafe(32))
            self.assertEqual(invalid.status_code, 400)
        self.assertEqual(self.reset(code).status_code, 429)
        self.assertEqual(self.reset(code, self.other_client("192.0.2.2")).status_code, 204)

    def test_login_started_before_reset_cannot_create_a_session_afterward(self):
        code = issue_reset_code(self.engine, self.username)
        verifying, resume = Event(), Event()

        def pause_verification(password, stored):
            verifying.set()
            if not resume.wait(10):
                raise TimeoutError("Reset did not finish")
            return verify_password(password, stored)

        with patch("app.auth.verify_password", side_effect=pause_verification), ThreadPoolExecutor() as pool:
            login = pool.submit(self.sign_in, self.password, self.other_client("192.0.2.2"))
            try:
                self.assertTrue(verifying.wait(10))
                self.assertEqual(self.reset(code).status_code, 204)
            finally:
                resume.set()
            self.assertEqual(login.result().status_code, 401)
        with self.engine.connect() as connection:
            self.assertIsNone(connection.scalar(select(recruiter_sessions.c.token_hash)))
