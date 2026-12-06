from datetime import datetime, timezone
from html import escape
import logging
import os

import yagmail


logger = logging.getLogger(__name__)


def _send_email(recipient: str, subject: str, plain_text: str, html_content: str) -> bool:
    sender = os.getenv("YAGMAIL_USER")
    password = os.getenv("YAGMAIL_PASSWORD")
    if not sender or not password:
        logger.warning("Email not sent because Yagmail is not configured.")
        return False

    try:
        mailer = yagmail.SMTP(user=sender, password=password)
        try:
            mailer.send(
                to=recipient,
                subject=subject,
                contents=[yagmail.raw(plain_text.replace("\n", " | ")), html_content],
            )
        finally:
            mailer.close()
    except Exception as error:
        logger.warning("Email delivery failed (%s).", type(error).__name__)
        return False

    return True


def _email_shell(preheader: str, heading: str, content: str) -> str:
    return f"""\
<!doctype html>
<html lang="en">
  <body style="margin:0;padding:24px 12px;background:#edf5f2;font-family:Arial,Helvetica,sans-serif;color:#173b3b;">
    <div style="display:none;max-height:0;overflow:hidden;opacity:0;">{escape(preheader)}</div>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:620px;margin:0 auto;background:#ffffff;border:1px solid #d5e4df;border-radius:16px;overflow:hidden;">
      <tr>
        <td style="padding:20px 28px;background:#103e3e;">
          <table role="presentation" cellspacing="0" cellpadding="0">
            <tr>
              <td width="38" height="38" align="center" valign="middle" style="width:38px;height:38px;border-radius:12px;background:#1a8375;color:#ffffff;font-size:20px;font-weight:bold;">H</td>
              <td style="padding-left:12px;color:#ffffff;">
                <div style="font-size:16px;font-weight:bold;letter-spacing:1px;">HYDRONIQ</div>
                <div style="margin-top:3px;color:#b9d8d0;font-size:11px;letter-spacing:1px;">WATER · COMMUNITY · ACTION</div>
              </td>
            </tr>
          </table>
        </td>
      </tr>
      <tr>
        <td style="padding:28px 30px 12px;">
          <div style="margin-bottom:9px;color:#d36b38;font-size:11px;font-weight:bold;letter-spacing:1.6px;text-transform:uppercase;">A Hydroniq update</div>
          <h1 style="margin:0;color:#123e40;font-size:25px;line-height:1.3;">{escape(heading)}</h1>
        </td>
      </tr>
      <tr>
        <td style="padding:8px 30px 28px;">{content}</td>
      </tr>
      <tr>
        <td style="padding:17px 30px;background:#f4f8f6;border-top:1px solid #e1ebe7;color:#627976;font-size:12px;line-height:1.6;">
          Hydroniq helps communities document water issues and follow their progress.<br>
          This is an automated message about a report submitted to Hydroniq.
        </td>
      </tr>
    </table>
  </body>
</html>"""


def _format_datetime(value: datetime | None) -> str:
    if value is None:
        return "Not recorded"
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%d %b %Y, %I:%M %p UTC")


def _detail_rows(fields: tuple[tuple[str, str], ...]) -> str:
    return "".join(
        f"""<tr>
          <td width="34%" style="padding:11px 12px;border-bottom:1px solid #e5eeeb;color:#587174;font-size:12px;font-weight:bold;letter-spacing:.3px;vertical-align:top;">{escape(label)}</td>
          <td style="padding:11px 12px;border-bottom:1px solid #e5eeeb;color:#163438;font-size:14px;line-height:1.55;overflow-wrap:anywhere;">{escape(value)}</td>
        </tr>"""
        for label, value in fields
    )


def _coordinates(latitude: float | None, longitude: float | None) -> str | None:
    if latitude is None or longitude is None:
        return None
    return f"{latitude:.6f}, {longitude:.6f}"


def send_email_verification(recipient: str, code: str) -> bool:
    html_content = _email_shell(
        "Your Hydroniq verification code expires in 10 minutes.",
        "Confirm your email to continue",
        f"""\
          <p style="margin:0 0 20px;color:#476361;font-size:15px;line-height:1.7;">Use this one-time code to verify the email address for your water report. It confirms you can receive updates about the report.</p>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #f1d4b8;border-radius:14px;background:#fff7ed;">
            <tr><td align="center" style="padding:9px 16px 0;color:#a35b2e;font-size:11px;font-weight:bold;letter-spacing:1.5px;">YOUR VERIFICATION CODE</td></tr>
            <tr><td align="center" style="padding:8px 16px 18px;color:#173b3b;font-size:36px;font-weight:bold;letter-spacing:9px;">{escape(code)}</td></tr>
          </table>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-left:4px solid #d67a42;background:#fffaf4;">
            <tr><td style="padding:12px 14px;color:#775841;font-size:13px;line-height:1.6;"><strong>Expires in 10 minutes.</strong> Hydroniq will never ask you to share this code with another person. If you did not request it, you can ignore this email.</td></tr>
          </table>""",
    )
    plain_text = (
        f"Your Hydroniq email verification code is {code}. "
        "It expires in 10 minutes. If you did not request it, ignore this email."
    )
    return _send_email(
        recipient,
        "Your Hydroniq email verification code",
        plain_text,
        html_content,
    )


def send_report_receipt(
    recipient: str,
    report_id: str,
    issue_type: str,
    area: str,
    description: str,
    state: str | None,
    district: str | None,
    created_at: datetime | None = None,
    reporter_name: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    location_accuracy_meters: float | None = None,
) -> bool:
    location = ", ".join(part for part in (area, district, state) if part) or "Not provided"
    submitted_at = _format_datetime(created_at)
    coordinates = _coordinates(latitude, longitude)
    if coordinates and location_accuracy_meters is not None:
        coordinates += f" (accuracy ±{location_accuracy_meters:.0f} m)"
    details = [
        ("Receipt number", report_id),
        ("Issue type", issue_type.replace("_", " ").title()),
        ("Reported location", location),
        ("Submitted", submitted_at),
        ("Reporter", reporter_name or "Anonymous"),
    ]
    if coordinates:
        details.append(("Device-provided GPS", coordinates))
    details.append(("Description", description))

    map_link = ""
    if latitude is not None and longitude is not None:
        map_url = (
            "https://www.openstreetmap.org/"
            f"?mlat={latitude}&mlon={longitude}#map=16/{latitude}/{longitude}"
        )
        map_link = (
            f'<div style="margin:0 0 16px;"><a href="{escape(map_url, quote=True)}" '
            'style="color:#14786e;font-size:13px;font-weight:bold;text-decoration:underline;">'
            "View reported coordinates on a map</a></div>"
        )

    html_content = _email_shell(
        f"Report receipt {report_id} · submitted {submitted_at}.",
        "Your report is in our community queue",
        f"""\
          <p style="margin:0 0 18px;color:#476361;font-size:15px;line-height:1.7;">Thank you for helping protect local water resources. Your report has been recorded; keep this receipt and tracking number for future updates.</p>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border-radius:12px;background:#e8f4ef;border:1px solid #cfe4da;">
            <tr>
              <td style="padding:13px 15px;color:#55756d;font-size:11px;font-weight:bold;letter-spacing:1.3px;">TRACKING NUMBER</td>
            </tr>
            <tr>
              <td style="padding:0 15px 15px;color:#123e40;font-size:20px;font-weight:bold;overflow-wrap:anywhere;">{escape(report_id)}</td>
            </tr>
          </table>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border:1px solid #e2ebe7;border-radius:10px;border-collapse:separate;overflow:hidden;">{_detail_rows(tuple(details))}</table>
          {map_link}
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-top:18px;border-left:4px solid #d67a42;background:#fff7ed;">
            <tr><td style="padding:13px 15px;color:#775841;font-size:13px;line-height:1.6;"><strong>Current status: Pending review.</strong><br>An administrator will review and update this report. We will email you when its status changes.</td></tr>
          </table>""",
    )
    plain_text = (
        "HYDRONIQ — WATER REPORT RECEIPT\n\n"
        f"Tracking number: {report_id}\n"
        f"Issue type: {issue_type.replace('_', ' ').title()}\n"
        f"Reported location: {location}\n"
        f"Submitted: {submitted_at}\n"
        f"Reporter: {reporter_name or 'Anonymous'}\n"
        f"Device-provided GPS: {coordinates or 'Not provided'}\n"
        f"Description: {description}\n"
        "Current status: Pending review.\n"
        "We will email you when the report status changes."
    )
    return _send_email(
        recipient,
        f"Hydroniq report receipt · {report_id}",
        plain_text,
        html_content,
    )


def send_report_status_update(
    recipient: str,
    report_id: str,
    status: str,
    issue_type: str,
    area: str,
    state: str | None,
    district: str | None,
    created_at: datetime | None,
    updated_at: datetime,
    latitude: float | None = None,
    longitude: float | None = None,
    location_accuracy_meters: float | None = None,
) -> bool:
    location = ", ".join(part for part in (area, district, state) if part) or "Not provided"
    status_label = status.title()
    coordinates = _coordinates(latitude, longitude)
    if coordinates and location_accuracy_meters is not None:
        coordinates += f" (accuracy ±{location_accuracy_meters:.0f} m)"
    details = [
        ("Tracking number", report_id),
        ("Issue type", issue_type.replace("_", " ").title()),
        ("Reported location", location),
        ("Status update", status_label),
        ("Updated", _format_datetime(updated_at)),
    ]
    if coordinates:
        details.append(("Device-provided GPS", coordinates))

    if status == "Resolved":
        note = (
            "An administrator has marked this report as resolved. "
            "If the issue is still present, submit a follow-up report and include this tracking number."
        )
        heading = "A status update on your water report"
    elif status == "In Progress":
        note = "An administrator has marked this report as in progress. We will let you know when its status changes."
        heading = "Your report is being reviewed"
    else:
        note = "An administrator updated the status of your water report."
        heading = "A status update on your water report"

    html_content = _email_shell(
        f"Report {report_id} status updated to {status_label}.",
        heading,
        f"""\
          <p style="margin:0 0 18px;color:#476361;font-size:15px;line-height:1.7;">{escape(note)}</p>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 18px;border:1px solid #e2ebe7;border-radius:10px;border-collapse:separate;overflow:hidden;">{_detail_rows(tuple(details))}</table>
          <p style="margin:0;color:#647b78;font-size:12px;line-height:1.6;">Original submission: {_format_datetime(created_at)}</p>""",
    )
    plain_text = (
        "HYDRONIQ — REPORT STATUS UPDATE\n\n"
        f"{note}\n\n"
        f"Tracking number: {report_id}\n"
        f"Issue type: {issue_type.replace('_', ' ').title()}\n"
        f"Reported location: {location}\n"
        f"Status: {status_label}\n"
        f"Updated: {_format_datetime(updated_at)}\n"
        f"Original submission: {_format_datetime(created_at)}"
    )
    return _send_email(
        recipient,
        f"Hydroniq report status: {status_label} · {report_id}",
        plain_text,
        html_content,
    )
