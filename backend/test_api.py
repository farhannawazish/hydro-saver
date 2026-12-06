import os
import unittest
from datetime import datetime, timezone
from email import message_from_string
from types import SimpleNamespace
from unittest.mock import patch

from bson import ObjectId
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from pydantic import ValidationError
import yagmail

from email_service import send_email_verification, send_report_receipt, send_report_status_update
import main
from seed_demo_data import DEMO_REPORTS, seed_demo_data


class FakeSeedCollection:
    def __init__(self):
        self.documents = {}
        self.indexes = []

    def create_index(self, field, unique, sparse):
        self.indexes.append((field, unique, sparse))

    def update_one(self, query, update, upsert):
        key = query["demo_key"]
        if key in self.documents:
            return SimpleNamespace(upserted_id=None)

        self.documents[key] = update["$setOnInsert"]
        return SimpleNamespace(upserted_id=ObjectId())


class FakeReports:
    def __init__(self):
        self.report_id = ObjectId()
        self.created_at = datetime.now(timezone.utc)
        self.updated_document = None
        self.recent_report_count = 0
        self.report_document = {
            "_id": self.report_id,
            "status": "Pending",
            "reporter_email": "reporter@example.com",
            "issue_type": "leak",
            "area": "north",
            "state": "Bihar",
            "district": "Patna",
            "created_at": self.created_at,
        }

    def insert_one(self, document):
        self.inserted_document = document
        return SimpleNamespace(inserted_id=self.report_id)

    def count_documents(self, _query):
        return self.recent_report_count

    def aggregate(self, pipeline):
        if pipeline[0]["$group"]["_id"] is None:
            return iter(
                [{"total": 3, "pending": 2, "resolved": 1, "demo_reports": 2}]
            )
        return iter([{"issue_type": "leak", "count": 2}])

    def find(self):
        return SimpleNamespace(
            sort=lambda *_: [
                {
                    "_id": self.report_id,
                    "issue_type": "leak",
                    "reporter_email": "private@example.com",
                    "created_at": self.created_at,
                }
            ]
        )

    def find_one_and_update(self, query, update, return_document):
        self.updated_document = update
        self.report_document.update(update["$set"])
        return self.report_document.copy()

    def find_one(self, query):
        if query["_id"] == self.report_id:
            return self.report_document.copy()
        return None


class FakeVerifications:
    def __init__(self):
        self.documents = {}
        self.indexes = []

    def create_index(self, field, expireAfterSeconds):
        self.indexes.append((field, expireAfterSeconds))

    def find_one(self, query):
        return self.documents.get(query["email"])

    def update_one(self, query, update, upsert=False):
        record = self.documents.setdefault(query["email"], {})
        record.update(update.get("$set", {}))
        for key in update.get("$unset", {}):
            record.pop(key, None)
        if "$inc" in update:
            for key, amount in update["$inc"].items():
                record[key] = record.get(key, 0) + amount
        return SimpleNamespace(upserted_id=None)

    def delete_one(self, query):
        self.documents.pop(query["email"], None)

    def find_one_and_delete(self, query):
        record = self.documents.get(query["email"])
        if (
            record is None
            or record.get("token_hash") != query["token_hash"]
            or record.get("verified_until") <= query["verified_until"]["$gt"]
        ):
            return None
        return self.documents.pop(query["email"])


class ReportEndpointTests(unittest.TestCase):
    def setUp(self):
        self.reports = FakeReports()
        self.verifications = FakeVerifications()
        token = "v" * 43
        self.verifications.documents["reporter@example.com"] = {
            "email": "reporter@example.com",
            "token_hash": main._email_hash(token),
            "verified_until": datetime.now(timezone.utc).replace(microsecond=0)
            + main.EMAIL_CODE_TTL,
        }
        self.database = {
            "reports": self.reports,
            "email_verifications": self.verifications,
        }
        self.verification_token = token
        self.database_patch = patch.object(
            main, "get_database", return_value=self.database
        )
        self.database_patch.start()
        self.addCleanup(self.database_patch.stop)
        self.email_patch = patch.object(main, "send_report_receipt", return_value=True)
        self.email_patch.start()
        self.addCleanup(self.email_patch.stop)
        self.status_email_patch = patch.object(
            main, "send_report_status_update", return_value=True
        )
        self.status_email_mock = self.status_email_patch.start()
        self.addCleanup(self.status_email_patch.stop)

    def test_create_and_list_reports_use_string_object_ids(self):
        created = main.create_report(
            main.ReportCreate(
                issue_type=" leak ",
                area=" north ",
                description=" pipe leak ",
                reporter_email="reporter@example.com",
                email_verification_token=self.verification_token,
                latitude=25.5941,
                longitude=85.1376,
                location_accuracy_meters=12.4,
            )
        )
        listed = main.get_reports()

        self.assertEqual(created["report_id"], str(self.reports.report_id))
        self.assertEqual(self.reports.inserted_document["area"], "north")
        self.assertTrue(created["email_sent"])
        self.assertEqual(created["created_at"], self.reports.inserted_document["created_at"].isoformat())
        self.assertEqual(self.reports.inserted_document["latitude"], 25.5941)
        self.assertEqual(self.reports.inserted_document["longitude"], 85.1376)
        self.assertEqual(self.reports.inserted_document["location_accuracy_meters"], 12.4)
        self.assertEqual(
            self.reports.inserted_document["reporter_email"],
            "reporter@example.com",
        )
        self.assertEqual(listed[0]["id"], str(self.reports.report_id))
        self.assertTrue(listed[0]["created_at"].endswith("+00:00"))
        self.assertNotIn("reporter_email", listed[0])

    def test_report_coordinates_must_be_a_valid_pair(self):
        with self.assertRaises(ValidationError):
            main.ReportCreate(
                issue_type="leak",
                area="north",
                description="pipe leak",
                reporter_email="reporter@example.com",
                email_verification_token=self.verification_token,
                latitude=25.5941,
            )

    def test_dashboard_and_issue_analytics_shapes(self):
        self.assertEqual(
            main.dashboard_stats(),
            {"total": 3, "pending": 2, "resolved": 1, "demo_reports": 2},
        )
        self.assertEqual(
            main.issue_analytics(),
            [{"issue_type": "leak", "count": 2}],
        )

    def test_status_update_and_invalid_object_id(self):
        result = main.update_report_status(
            str(self.reports.report_id), "Resolved"
        )

        self.assertEqual(result["status"], "Resolved")
        self.assertEqual(self.reports.updated_document["$set"]["status"], "Resolved")
        self.assertIsInstance(
            self.reports.updated_document["$set"]["status_updated_at"],
            datetime,
        )
        self.assertTrue(result["email_sent"])
        self.status_email_mock.assert_called_once()

    def test_unchanged_status_does_not_send_a_duplicate_email(self):
        result = main.update_report_status(str(self.reports.report_id), "Pending")

        self.assertFalse(result["email_sent"])
        self.status_email_mock.assert_not_called()

        with patch.object(main, "get_database") as get_database:
            with self.assertRaises(HTTPException) as raised:
                main.update_report_status("invalid-id", "Resolved")

        self.assertEqual(raised.exception.status_code, 400)
        get_database.assert_not_called()

    def test_email_failure_keeps_saved_report_and_returns_tracking_id(self):
        with patch.object(main, "send_report_receipt", return_value=False):
            result = main.create_report(
                main.ReportCreate(
                    issue_type="leak",
                    area="north",
                    description="pipe leak",
                    reporter_email="reporter@example.com",
                    email_verification_token=self.verification_token,
                )
            )

        self.assertEqual(result["report_id"], str(self.reports.report_id))
        self.assertFalse(result["email_sent"])
        self.assertEqual(
            self.reports.inserted_document["reporter_email"],
            "reporter@example.com",
        )
        self.assertNotIn("reporter@example.com", self.verifications.documents)

    def test_report_requires_a_single_use_email_verification(self):
        self.verifications.documents.clear()
        with self.assertRaises(HTTPException) as raised:
            main.create_report(
                main.ReportCreate(
                    issue_type="leak",
                    area="north",
                    description="pipe leak",
                    reporter_email="reporter@example.com",
                    email_verification_token=self.verification_token,
                )
            )

        self.assertEqual(raised.exception.status_code, 403)

    def test_daily_email_report_limit(self):
        self.reports.recent_report_count = main.DAILY_REPORT_LIMIT
        with self.assertRaises(HTTPException) as raised:
            main.create_report(
                main.ReportCreate(
                    issue_type="leak",
                    area="north",
                    description="pipe leak",
                    reporter_email="reporter@example.com",
                    email_verification_token=self.verification_token,
                )
            )

        self.assertEqual(raised.exception.status_code, 429)
        self.assertIsNone(getattr(self.reports, "inserted_document", None))

    def test_email_verification_returns_single_use_submission_token(self):
        email = "reporter@example.com"
        code = "123456"
        self.verifications.documents[email] = {
            "email": email,
            "code_hash": main._email_hash(code),
            "expires_at": datetime.now(timezone.utc) + main.EMAIL_CODE_TTL,
            "attempts": 0,
        }
        result = main.confirm_email_verification(
            main.EmailVerificationConfirm(email=email, code=code)
        )
        record = self.verifications.documents[email]

        self.assertEqual(len(result["verification_token"]), 43)
        self.assertEqual(
            record["token_hash"], main._email_hash(result["verification_token"])
        )
        self.assertNotIn("code_hash", record)

    def test_incorrect_email_codes_are_limited(self):
        email = "reporter@example.com"
        self.verifications.documents[email] = {
            "email": email,
            "code_hash": main._email_hash("123456"),
            "expires_at": datetime.now(timezone.utc) + main.EMAIL_CODE_TTL,
            "attempts": 0,
        }
        for _ in range(main.EMAIL_CODE_MAX_ATTEMPTS):
            with self.assertRaises(HTTPException) as raised:
                main.confirm_email_verification(
                    main.EmailVerificationConfirm(email=email, code="654321")
                )
            self.assertEqual(raised.exception.status_code, 400)

        with self.assertRaises(HTTPException) as raised:
            main.confirm_email_verification(
                main.EmailVerificationConfirm(email=email, code="654321")
            )
        self.assertEqual(raised.exception.status_code, 429)

    def test_email_verification_sends_code_and_stores_only_its_hash(self):
        email = "reporter@example.com"
        with (
            patch.object(main, "validate_email") as validate,
            patch.object(main, "send_email_verification", return_value=True) as send,
            patch.object(main.secrets, "randbelow", return_value=123456),
        ):
            result = main.request_email_verification(
                main.EmailVerificationRequest(email=email)
            )

        self.assertIn("sent", result["message"])
        validate.assert_called_once_with(email, check_deliverability=True)
        send.assert_called_once_with(email, "123456")
        self.assertEqual(
            self.verifications.documents[email]["code_hash"],
            main._email_hash("123456"),
        )
        self.assertNotIn("123456", str(self.verifications.documents[email]))

    def test_email_verification_request_is_rate_limited(self):
        email = "reporter@example.com"
        self.verifications.documents[email] = {
            "email": email,
            "sent_at": datetime.now(timezone.utc),
        }
        with patch.object(main, "validate_email"):
            with self.assertRaises(HTTPException) as raised:
                main.request_email_verification(
                    main.EmailVerificationRequest(email=email)
                )

        self.assertEqual(raised.exception.status_code, 429)

    def test_admin_login_token_is_required_for_status_management(self):
        with patch.dict(
            os.environ,
            {
                "ADMIN_USERNAME": "hydroniq-admin",
                "ADMIN_PASSWORD": "safe-test-password",
                "ADMIN_TOKEN_SECRET": "test-token-secret-with-at-least-32-characters",
            },
        ):
            with self.assertRaises(HTTPException) as missing:
                main.require_admin(None)
            self.assertEqual(missing.exception.status_code, 401)

            login = main.admin_login(
                main.AdminLogin(
                    username="hydroniq-admin",
                    password="safe-test-password",
                )
            )
            username = main.require_admin(
                HTTPAuthorizationCredentials(
                    scheme="Bearer",
                    credentials=login["access_token"],
                )
            )
            self.assertEqual(username, "hydroniq-admin")

            with self.assertRaises(HTTPException) as invalid:
                main.require_admin(
                    HTTPAuthorizationCredentials(
                        scheme="Bearer",
                        credentials=login["access_token"] + "tampered",
                    )
                )
            self.assertEqual(invalid.exception.status_code, 401)

    def test_status_route_rejects_anonymous_and_accepts_admin_requests(self):
        with patch.dict(
            os.environ,
            {
                "ADMIN_USERNAME": "hydroniq-admin",
                "ADMIN_PASSWORD": "safe-test-password",
                "ADMIN_TOKEN_SECRET": "test-token-secret-with-at-least-32-characters",
            },
        ):
            client = TestClient(main.app)
            path = f"/api/reports/{self.reports.report_id}/status"
            anonymous = client.patch(path, params={"status": "Resolved"})
            self.assertEqual(anonymous.status_code, 401)

            login = client.post(
                "/api/admin/login",
                json={
                    "username": "hydroniq-admin",
                    "password": "safe-test-password",
                },
            )
            self.assertEqual(login.status_code, 200)
            updated = client.patch(
                path,
                params={"status": "Resolved"},
                headers={"Authorization": f"Bearer {login.json()['access_token']}"},
            )
            self.assertEqual(updated.status_code, 200)

    def test_receipt_uses_configured_yagmail_sender(self):
        with (
            patch.dict(
                os.environ,
                {
                    "YAGMAIL_USER": "sender@example.com",
                    "YAGMAIL_PASSWORD": "test-app-password",
                },
            ),
            patch("email_service.yagmail.SMTP") as smtp,
        ):
            sent = send_report_receipt(
                recipient="reporter@example.com",
                report_id="abc123",
                issue_type="leak",
                area="North Ward",
                description="<script>alert(1)</script>",
                state="Example State",
                district="Example District",
                created_at=datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc),
                reporter_name="Farhan",
                latitude=25.5941,
                longitude=85.1376,
                location_accuracy_meters=12.4,
            )

        self.assertTrue(sent)
        smtp.assert_called_once_with(
            user="sender@example.com",
            password="test-app-password",
        )
        smtp.return_value.send.assert_called_once()
        contents = smtp.return_value.send.call_args.kwargs["contents"]
        self.assertIn("abc123", contents[0])
        self.assertIsInstance(contents[0], yagmail.raw)
        self.assertIn("HYDRONIQ", contents[1])
        self.assertIn("Submitted", contents[1])
        self.assertIn("Device-provided GPS", contents[1])
        self.assertIn("25.594100, 85.137600", contents[1])
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", contents[1])
        self.assertNotIn("<script>", contents[1])
        smtp.return_value.close.assert_called_once()

    def test_yagmail_message_contains_html_and_plain_text_alternatives(self):
        contents = [
            yagmail.raw("Hydroniq receipt | Report received"),
            "<html><body><h1>Hydroniq receipt</h1></body></html>",
        ]
        mailer = yagmail.SMTP(
            user="sender@example.com",
            password="test-app-password",
        )
        _, message = mailer.prepare_send(
            to="reporter@example.com",
            subject="Test receipt",
            contents=contents,
        )
        parts = message_from_string(message).walk()
        content_types = [part.get_content_type() for part in parts]

        self.assertIn("text/plain", content_types)
        self.assertIn("text/html", content_types)

    def test_status_update_email_includes_resolution_and_tracking_details(self):
        with (
            patch.dict(
                os.environ,
                {
                    "YAGMAIL_USER": "sender@example.com",
                    "YAGMAIL_PASSWORD": "test-app-password",
                },
            ),
            patch("email_service.yagmail.SMTP") as smtp,
        ):
            sent = send_report_status_update(
                recipient="reporter@example.com",
                report_id="abc123",
                status="Resolved",
                issue_type="leaking_tap",
                area="North Ward",
                state="Bihar",
                district="Patna",
                created_at=datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc),
                updated_at=datetime(2026, 12, 6, 11, 0, tzinfo=timezone.utc),
            )

        self.assertTrue(sent)
        contents = smtp.return_value.send.call_args.kwargs["contents"]
        self.assertIn("marked this report as resolved", contents[0])
        self.assertIsInstance(contents[0], yagmail.raw)
        self.assertIn("Resolved", contents[1])
        self.assertIn("abc123", contents[1])
        smtp.return_value.close.assert_called_once()

    def test_verification_email_contains_custom_html_and_plain_fallback(self):
        with (
            patch.dict(
                os.environ,
                {
                    "YAGMAIL_USER": "sender@example.com",
                    "YAGMAIL_PASSWORD": "test-app-password",
                },
            ),
            patch("email_service.yagmail.SMTP") as smtp,
        ):
            sent = send_email_verification("reporter@example.com", "413078")

        self.assertTrue(sent)
        contents = smtp.return_value.send.call_args.kwargs["contents"]
        self.assertIsInstance(contents[0], yagmail.raw)
        self.assertIn("YOUR VERIFICATION CODE", contents[1])
        self.assertIn("413078", contents[1])
        self.assertIn("background:#103e3e", contents[1])

    def test_receipt_reports_missing_yagmail_configuration(self):
        with (
            patch.dict(
                os.environ,
                {"YAGMAIL_USER": "", "YAGMAIL_PASSWORD": ""},
            ),
            patch("email_service.yagmail.SMTP") as smtp,
            self.assertLogs("email_service", level="WARNING"),
        ):
            sent = send_report_receipt(
                recipient="reporter@example.com",
                report_id="abc123",
                issue_type="leak",
                area="North Ward",
                description="Water is leaking",
                state=None,
                district=None,
            )

        self.assertFalse(sent)
        smtp.assert_not_called()

    def test_demo_seed_is_labeled_and_idempotent(self):
        collection = FakeSeedCollection()

        first_run = seed_demo_data(collection)
        second_run = seed_demo_data(collection)

        self.assertEqual(first_run, (len(DEMO_REPORTS), 0))
        self.assertEqual(second_run, (0, len(DEMO_REPORTS)))
        self.assertEqual(len(collection.documents), len(DEMO_REPORTS))
        self.assertTrue(all(report["is_demo"] for report in collection.documents.values()))
        self.assertTrue(
            all(report["reporter_name"] == "Hydroniq demo"
                for report in collection.documents.values())
        )


if __name__ == "__main__":
    unittest.main()
