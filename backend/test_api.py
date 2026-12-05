import os
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from bson import ObjectId
from fastapi import HTTPException

from email_service import send_report_receipt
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

    def insert_one(self, document):
        self.inserted_document = document
        return SimpleNamespace(inserted_id=self.report_id)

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
        return {"_id": query["_id"], "status": update["$set"]["status"]}


class ReportEndpointTests(unittest.TestCase):
    def setUp(self):
        self.reports = FakeReports()
        self.database_patch = patch.object(
            main, "get_database", return_value={"reports": self.reports}
        )
        self.database_patch.start()
        self.addCleanup(self.database_patch.stop)
        self.email_patch = patch.object(main, "send_report_receipt", return_value=True)
        self.email_patch.start()
        self.addCleanup(self.email_patch.stop)

    def test_create_and_list_reports_use_string_object_ids(self):
        created = main.create_report(
            main.ReportCreate(
                issue_type=" leak ",
                area=" north ",
                description=" pipe leak ",
                reporter_email="reporter@example.com",
            )
        )
        listed = main.get_reports()

        self.assertEqual(created["report_id"], str(self.reports.report_id))
        self.assertEqual(self.reports.inserted_document["area"], "north")
        self.assertTrue(created["email_sent"])
        self.assertEqual(
            self.reports.inserted_document["reporter_email"],
            "reporter@example.com",
        )
        self.assertEqual(listed[0]["id"], str(self.reports.report_id))
        self.assertTrue(listed[0]["created_at"].endswith("+00:00"))
        self.assertNotIn("reporter_email", listed[0])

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
        result = main.update_report_status(str(self.reports.report_id), "Resolved")

        self.assertEqual(result["status"], "Resolved")
        self.assertEqual(
            self.reports.updated_document,
            {"$set": {"status": "Resolved"}},
        )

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
                )
            )

        self.assertEqual(result["report_id"], str(self.reports.report_id))
        self.assertFalse(result["email_sent"])
        self.assertEqual(
            self.reports.inserted_document["reporter_email"],
            "reporter@example.com",
        )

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
                description="Water is leaking",
                state="Example State",
                district="Example District",
            )

        self.assertTrue(sent)
        smtp.assert_called_once_with(
            user="sender@example.com",
            password="test-app-password",
        )
        smtp.return_value.send.assert_called_once()
        self.assertIn("abc123", smtp.return_value.send.call_args.kwargs["contents"])
        smtp.return_value.close.assert_called_once()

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
