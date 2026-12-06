from html import escape
import logging
import os

import yagmail


logger = logging.getLogger(__name__)


def _send_email(recipient: str, subject: str, contents: list[str]) -> bool:
    sender = os.getenv("YAGMAIL_USER")
    password = os.getenv("YAGMAIL_PASSWORD")
    if not sender or not password:
        logger.warning("Email not sent because Yagmail is not configured.")
        return False

    try:
        mailer = yagmail.SMTP(user=sender, password=password)
        try:
            mailer.send(to=recipient, subject=subject, contents=contents)
        finally:
            mailer.close()
    except Exception as error:
        logger.warning("Email delivery failed (%s).", type(error).__name__)
        return False

    return True


def send_email_verification(recipient: str, code: str) -> bool:
    html_content = f"""\
<!doctype html>
<html lang="en">
  <body style="margin:0;padding:24px 12px;background:#eef6f4;font-family:Arial,sans-serif;color:#163438;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #d5e6e1;border-radius:16px;overflow:hidden;">
      <tr>
        <td style="padding:28px 30px;background:#0f4c52;color:#ffffff;">
          <div style="font-size:13px;font-weight:bold;letter-spacing:2px;color:#a7f3d0;">HYDRONIQ</div>
          <div style="margin-top:8px;font-size:23px;font-weight:bold;">Verify your email</div>
        </td>
      </tr>
      <tr>
        <td style="padding:30px;">
          <p style="margin:0 0 16px;font-size:16px;line-height:1.6;">Enter this one-time code to confirm your email before sending a water problem report.</p>
          <div style="padding:18px;text-align:center;background:#e6f7f3;border:1px solid #b7e4d8;border-radius:12px;color:#0f766e;font-size:32px;font-weight:bold;letter-spacing:8px;">{escape(code)}</div>
          <p style="margin:18px 0 0;color:#526b6e;font-size:14px;line-height:1.6;">This code expires in 10 minutes. If you did not request it, you can ignore this message.</p>
        </td>
      </tr>
      <tr>
        <td style="padding:16px 30px;background:#f7faf9;color:#647b7e;font-size:12px;">Hydroniq · Water reports for stronger communities</td>
      </tr>
    </table>
  </body>
</html>"""
    plain_text = (
        f"Your Hydroniq email verification code is {code}. "
        "It expires in 10 minutes."
    )
    return _send_email(
        recipient,
        "Verify your email for Hydroniq",
        [plain_text, html_content],
    )


def send_report_receipt(
    recipient: str,
    report_id: str,
    issue_type: str,
    area: str,
    description: str,
    state: str | None,
    district: str | None,
) -> bool:
    location = ", ".join(part for part in (area, district, state) if part)
    plain_text = (
        "Your water problem report has been received.\n\n"
        f"Tracking ID: {report_id}\n"
        f"Issue: {issue_type}\n"
        f"Location: {location}\n"
        f"Description: {description}\n"
        "Status: Pending\n\n"
        "You can use the tracking ID to find your report in Hydroniq."
    )
    fields = (
        ("Tracking ID", report_id),
        ("Issue", issue_type),
        ("Location", location),
        ("Description", description),
        ("Status", "Pending"),
    )
    rows = "".join(
        f"""<tr>
          <td style="padding:10px 12px;border-bottom:1px solid #e5eeeb;color:#587174;font-size:13px;font-weight:bold;vertical-align:top;">{escape(label)}</td>
          <td style="padding:10px 12px;border-bottom:1px solid #e5eeeb;color:#163438;font-size:14px;line-height:1.5;overflow-wrap:anywhere;">{escape(value)}</td>
        </tr>"""
        for label, value in fields
    )
    html_content = f"""\
<!doctype html>
<html lang="en">
  <body style="margin:0;padding:24px 12px;background:#eef6f4;font-family:Arial,sans-serif;color:#163438;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;margin:0 auto;background:#ffffff;border:1px solid #d5e6e1;border-radius:16px;overflow:hidden;">
      <tr>
        <td style="padding:28px 30px;background:#0f4c52;color:#ffffff;">
          <div style="font-size:13px;font-weight:bold;letter-spacing:2px;color:#a7f3d0;">HYDRONIQ · COMMUNITY WATER ACTION</div>
          <div style="margin-top:10px;font-size:24px;font-weight:bold;line-height:1.3;">We received your report</div>
          <div style="margin-top:6px;color:#d4e9e5;font-size:14px;line-height:1.5;">Thank you for helping protect local water resources.</div>
        </td>
      </tr>
      <tr>
        <td style="padding:26px 30px;">
          <p style="margin:0 0 18px;font-size:15px;line-height:1.6;">Your report is now in the Hydroniq community queue. Keep your tracking ID to check progress.</p>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border:1px solid #e5eeeb;border-radius:10px;border-collapse:separate;overflow:hidden;">{rows}</table>
          <div style="margin-top:20px;padding:14px 16px;background:#e6f7f3;border-left:4px solid #0f766e;border-radius:6px;color:#24534d;font-size:13px;line-height:1.6;">Your report status may change after an authorized Hydroniq administrator reviews it.</div>
        </td>
      </tr>
      <tr>
        <td style="padding:16px 30px;background:#f7faf9;color:#647b7e;font-size:12px;line-height:1.5;">Hydroniq · Open infrastructure for stronger communities</td>
      </tr>
    </table>
  </body>
</html>"""
    return _send_email(
        recipient,
        f"Hydroniq report receipt — {report_id}",
        [plain_text, html_content],
    )
