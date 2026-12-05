import logging
import os

import yagmail


logger = logging.getLogger(__name__)


def send_report_receipt(
    recipient: str,
    report_id: str,
    issue_type: str,
    area: str,
    description: str,
    state: str | None,
    district: str | None,
) -> bool:
    sender = os.getenv("YAGMAIL_USER")
    password = os.getenv("YAGMAIL_PASSWORD")
    if not sender or not password:
        logger.warning("Email receipt not sent because Yagmail is not configured.")
        return False

    location = ", ".join(part for part in (area, district, state) if part)
    contents = (
        "Your water problem report has been received.\n\n"
        f"Tracking ID: {report_id}\n"
        f"Issue: {issue_type}\n"
        f"Location: {location}\n"
        f"Description: {description}\n"
        "Status: Pending\n\n"
        "You can use the tracking ID to find your report in Hydroniq."
    )

    try:
        mailer = yagmail.SMTP(user=sender, password=password)
        try:
            mailer.send(
                to=recipient,
                subject=f"Hydroniq report receipt — {report_id}",
                contents=contents,
            )
        finally:
            mailer.close()
    except Exception as error:
        logger.warning(
            "Email receipt delivery failed (%s).",
            type(error).__name__,
        )
        return False

    return True
