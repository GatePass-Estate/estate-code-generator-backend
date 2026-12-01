import logging
from datetime import datetime
from html import escape as _esc
from zoneinfo import ZoneInfo

import resend
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from sendbyte import AsyncSendByte

from app.core.config import settings
from app.libs.geoip import lookup_ip_location
from app.schemas.notification import NotificationType

logger = logging.getLogger(__name__)

# ── Email provider setup ────────────────────────────────────────────────────
# Sendbyte / Resend use noreply; SMTP must use the authenticated mailbox.
_API_EMAIL_FROM = f"{settings.MAIL_FROM_NAME} <noreply@gatepassng.com>"

# Sendbyte (primary)
_sendbyte: AsyncSendByte | None = None
if settings.SENDBYTE_API_KEY:
    _sendbyte = AsyncSendByte(settings.SENDBYTE_API_KEY)

# Resend (secondary)
if settings.RESEND_API_KEY:
    resend.api_key = settings.RESEND_API_KEY

# SMTP (tertiary fallback)
_conf = ConnectionConfig(
    MAIL_USERNAME=settings.MAIL_USERNAME,
    MAIL_PASSWORD=settings.MAIL_PASSWORD,
    MAIL_FROM=settings.MAIL_FROM,
    MAIL_FROM_NAME=settings.MAIL_FROM_NAME,
    MAIL_PORT=settings.MAIL_PORT,
    MAIL_SERVER=settings.MAIL_SERVER,
    MAIL_SSL_TLS=settings.MAIL_SSL_TLS,
    MAIL_STARTTLS=settings.MAIL_STARTTLS,
    USE_CREDENTIALS=True,
    VALIDATE_CERTS=True,
)

_LOGO_URL = (
    "https://res.cloudinary.com/dcozenahn/image/upload"
    "/v1773876604/gatepass_ng_Gate_Pass_so5mc2.png"
)
_BTN_COLOR = "#113e55"
_TEXT_COLOR = "#172024"
_HEADING_COLOR = "#113e55"
_FRONTEND_BASE_URL = settings.FRONTEND_BASE_URL
_WAT = ZoneInfo("Africa/Lagos")


def _text_to_html(text: str) -> str:
    """Escape text and convert newlines to <br> for HTML emails."""
    return _esc(text).replace("\r\n", "\n").replace("\n", "<br>")


def _subject(s: str) -> str:
    """Sanitize a user-controlled subject: collapse whitespace, cap length."""
    return " ".join(s.split())[:150]


async def _device_location_time_block(
    ip_address: str | None, device_name: str | None
) -> str:
    """Build an HTML block with device, location, and time info."""
    parts: list[str] = []
    if device_name:
        parts.append(f"<b>Device:</b> {_esc(device_name)}")
    if ip_address and ip_address != "unknown":
        try:
            location = await lookup_ip_location(ip_address)
        except Exception:
            logger.warning("GeoIP lookup failed for %s", ip_address)
            location = None
        location_display = (
            f"{_esc(location)} (IP {_esc(ip_address)})"
            if location
            else f"IP {_esc(ip_address)}"
        )
        parts.append(f"<b>Location:</b> {location_display}")
    now_wat = datetime.now(_WAT).strftime("%d %b %Y, %I:%M %p WAT")
    parts.append(f"<b>Time:</b> {now_wat}")
    return "<br>".join(parts)


def _build_email(
    heading: str,
    first_name: str,
    instruction: str,
    button_label: str | None = None,
    button_href: str | None = None,
    instruction_is_html: bool = False,
) -> str:
    """Builds a full email HTML string using the GatePass branded template."""
    heading = _esc(heading)
    first_name = _esc(first_name.strip() or "there")
    if not instruction_is_html:
        instruction = _esc(instruction)
    if button_label:
        button_label = _esc(button_label)
    button_row = ""
    if button_label and button_href:
        button_href = _esc(button_href)
        button_row = f"""
          <!-- CTA Button -->
          <tr>
            <td
              align="left"
              class="button-cell content-group"
              style="padding-bottom: 71px; padding-left: 36px; width: 100%"
            >
              <a
                href="{button_href}"
                class="button"
                style="
                  display: inline-block;
                  width: 100%;
                  max-width: 526px;
                  padding: 20px 32px;
                  box-sizing: border-box;
                  background-color: {_BTN_COLOR};
                  color: #ffffff;
                  font-size: 16px;
                  font-weight: 600;
                  text-decoration: none;
                  border-radius: 8px;
                  text-align: center;
                "
              >
                {button_label}
              </a>
            </td>
          </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="X-UA-Compatible" content="IE=edge" />
  <link
    href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap"
    rel="stylesheet"
  />
  <link
    href="https://fonts.googleapis.com/css2?family=Ubuntu+Sans:wght@400;600&display=swap"
    rel="stylesheet"
  />
  <style>
    @media only screen and (max-width: 620px) {{
      .wrapper {{
        padding: 80px 31px 16px 31px !important;
      }}
      .content {{
        max-width: 100% !important;
      }}
      .logo {{
        padding-bottom: 17px !important;
      }}
      .logo img {{
        width: 166px !important;
        height: 68px !important;
        max-width: 166px !important;
      }}
      .heading {{
        font-size: 21px !important;
      }}
      .heading-cell {{
        padding-left: 16px !important;
        padding-right: 16px !important;
        padding-bottom: 33px !important;
      }}
      .button {{
        width: 100% !important;
        max-width: 100% !important;
        padding: 8px 16px !important;
        font-size: 14px !important;
        box-sizing: border-box !important;
      }}
      .body-text {{
        font-size: 12px !important;
      }}
      .body-text.instruction-text {{
        margin-bottom: 27px !important;
        line-height: 20px !important;
      }}
      .content-group {{
        padding-left: 16px !important;
      }}
      .content-group .body-text {{
        font-weight: 500 !important;
      }}
      .button-cell {{
        padding-bottom: 27px !important;
      }}
    }}
  </style>
</head>
<body
  style="
    margin: 0;
    padding: 0;
    background-color: #ffffff;
    font-family:
      'Ubuntu Sans',
      Ubuntu,
      -apple-system,
      BlinkMacSystemFont,
      'Segoe UI',
      sans-serif;
  "
>
  <table
    role="presentation"
    cellpadding="0"
    cellspacing="0"
    width="100%"
    style="background-color: #ffffff"
  >
    <tr>
      <td align="center" class="wrapper" style="padding: 164px 20px">
        <table
          role="presentation"
          cellpadding="0"
          cellspacing="0"
          width="100%"
          class="content"
          style="max-width: 600px; margin: 0 auto"
        >
          <!-- Logo -->
          <tr>
            <td align="left" class="logo" style="padding-bottom: 27px">
              <img
                src="{_LOGO_URL}"
                width="254"
                height="104"
                alt="Gate Pass"
                style="display: block; max-width: 100%; height: auto"
              />
            </td>
          </tr>
          <!-- Main Heading -->
          <tr>
            <td
              align="left"
              class="heading-cell"
              style="
                padding-bottom: 27px;
                padding-left: 30px;
                padding-right: 30px;
              "
            >
              <h1
                class="heading"
                style="
                  margin: 0;
                  font-size: 50px;
                  font-weight: 600;
                  color: {_HEADING_COLOR};
                  font-family:
                    'Ubuntu Sans',
                    Ubuntu,
                    -apple-system,
                    BlinkMacSystemFont,
                    'Segoe UI',
                    sans-serif;
                "
              >
                {heading}
              </h1>
            </td>
          </tr>
          <!-- Body Content -->
          <tr>
            <td
              class="content-group"
              style="
                padding: 0 16px 0px 16px;
                padding-left: 36px;
                font-family:
                  'Inter',
                  -apple-system,
                  BlinkMacSystemFont,
                  sans-serif;
              "
            >
              <p
                class="body-text"
                style="
                  margin: 0;
                  font-size: 16px;
                  line-height: 1.8;
                  color: {_TEXT_COLOR};
                  text-align: left;
                "
              >
                Hi {first_name},
              </p>
              <p
                class="body-text instruction-text"
                style="
                  margin: 27px 0 62px 0;
                  font-size: 16px;
                  line-height: 24px;
                  color: {_TEXT_COLOR};
                  text-align: left;
                "
              >
                {instruction}
              </p>
            </td>
          </tr>
          {button_row}
          <!-- Closing -->
          <tr>
            <td class="content-group" style="padding-left: 36px">
              <p
                class="body-text"
                style="
                  margin: 0;
                  font-size: 16px;
                  line-height: 1.8;
                  color: {_TEXT_COLOR};
                  text-align: left;
                "
              >
                Thanks,<br />
                GatePass Team
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


async def _send_via_sendbyte(subject: str, recipient: str, body: str) -> None:
    """Send email via Sendbyte (primary provider)."""
    await _sendbyte.send_email(
        from_=_API_EMAIL_FROM,
        to=recipient,
        subject=subject,
        html=body,
    )


async def _send_via_resend(subject: str, recipient: str, body: str) -> None:
    """Send email via Resend (secondary provider)."""
    await resend.Emails.send_async(
        {
            "from": _API_EMAIL_FROM,
            "to": [recipient],
            "subject": subject,
            "html": body,
        }
    )


async def _send_via_smtp(subject: str, recipient: str, body: str) -> None:
    """Send email via SMTP (tertiary fallback)."""
    message = MessageSchema(
        subject=subject,
        recipients=[recipient],
        body=body,
        subtype=MessageType.html,
    )
    await FastMail(_conf).send_message(message)


async def _send(subject: str, recipient: str, body: str) -> None:
    if settings.MAIL_DEV_MODE:
        logger.info(
            "MAIL_DEV_MODE — suppressed email to=%s subject=%r",
            recipient,
            subject,
        )
        return

    providers = []
    if _sendbyte:
        providers.append(("sendbyte", _send_via_sendbyte))
    if settings.RESEND_API_KEY:
        providers.append(("resend", _send_via_resend))
    if settings.MAIL_USERNAME:
        providers.append(("smtp", _send_via_smtp))

    if not providers:
        logger.warning(
            "No email provider configured — skipping email to %s",
            recipient,
        )
        return

    for name, send_fn in providers:
        try:
            await send_fn(subject, recipient, body)
            logger.info(
                "Email sent via %s to=%s subject=%r",
                name,
                recipient,
                subject,
            )
            return
        except Exception:
            logger.exception(
                "Email via %s failed for %s — trying next provider",
                name,
                recipient,
            )

    logger.error(
        "All email providers failed for %s subject=%r",
        recipient,
        subject,
    )


async def send_login_new_device_email(
    email: str,
    first_name: str,
    ip_address: str,
    device_name: str,
    is_2fa_pending: bool = False,
) -> None:
    context = await _device_location_time_block(ip_address, device_name)
    if is_2fa_pending:
        subject = "Login attempt on your GatePass account"
        heading = "Login Attempt Detected"
        details = (
            "Someone attempted to sign in to your GatePass account "
            "from a new device."
            f"<br><br>{context}<br><br>"
            "If this was you, no action is needed. "
            "If you don't recognise this activity, change your "
            "password immediately and contact your administrator."
        )
    else:
        subject = "New sign-in to your GatePass account"
        heading = "New Sign-In Detected"
        details = (
            "We noticed a new sign-in to your GatePass account."
            f"<br><br>{context}<br><br>"
            "If this was you, no action is needed. "
            "If you don't recognise this activity, change your "
            "password immediately and contact your administrator."
        )
    body = _build_email(
        heading=heading,
        first_name=first_name,
        instruction=details,
        instruction_is_html=True,
        button_label="Secure My Account",
        button_href=f"{_FRONTEND_BASE_URL}/settings/security",
    )
    await _send(subject, email, body)


async def send_password_changed_email(
    email: str,
    first_name: str,
    ip_address: str | None = None,
    device_name: str | None = None,
) -> None:
    context = await _device_location_time_block(ip_address, device_name)
    details = (
        "Your GatePass password was successfully changed."
        f"<br><br>{context}<br><br>"
        "If you did not make this change, contact your "
        "administrator immediately."
    )
    body = _build_email(
        heading="Password Changed",
        first_name=first_name,
        instruction=details,
        instruction_is_html=True,
    )
    await _send("Your GatePass password was changed", email, body)


async def send_two_fa_enabled_email(
    email: str,
    first_name: str,
    ip_address: str | None = None,
    device_name: str | None = None,
) -> None:
    context = await _device_location_time_block(ip_address, device_name)
    details = (
        "Two-factor authentication has been enabled on your GatePass "
        "account. Your account is now more secure."
        f"<br><br>{context}<br><br>"
        "If you did not make this change, please contact your "
        "administrator immediately."
    )
    body = _build_email(
        heading="Two-Factor Authentication Enabled",
        first_name=first_name,
        instruction=details,
        instruction_is_html=True,
    )
    await _send("Two-factor authentication enabled", email, body)


async def send_two_fa_disabled_email(
    email: str,
    first_name: str,
    ip_address: str | None = None,
    device_name: str | None = None,
) -> None:
    context = await _device_location_time_block(ip_address, device_name)
    details = (
        "Two-factor authentication has been disabled on your GatePass "
        "account."
        f"<br><br>{context}<br><br>"
        "If you did not make this change, please contact your "
        "administrator immediately and re-enable 2FA."
    )
    body = _build_email(
        heading="Two-Factor Authentication Disabled",
        first_name=first_name,
        instruction=details,
        instruction_is_html=True,
    )
    await _send("Two-factor authentication disabled", email, body)


async def send_two_fa_recovery_used_email(
    email: str,
    first_name: str,
    ip_address: str | None = None,
    device_name: str | None = None,
) -> None:
    context = await _device_location_time_block(ip_address, device_name)
    details = (
        "A recovery code was used to access your GatePass account. "
        "Two-factor authentication has been disabled as a result."
        f"<br><br>{context}<br><br>"
        "If this was not you, your account may be compromised. "
        "Please change your password immediately. "
        "Otherwise, re-enable 2FA from your security settings."
    )
    body = _build_email(
        heading="Recovery Code Used",
        first_name=first_name,
        instruction=details,
        instruction_is_html=True,
        button_label="Manage Security",
        button_href=f"{_FRONTEND_BASE_URL}/settings/security",
    )
    await _send("A recovery code was used on your account", email, body)


async def send_role_promoted_email(
    email: str, first_name: str, new_role: str, estate_name: str
) -> None:
    role_display = new_role.replace("_", " ").title()
    body = _build_email(
        heading="You've Been Promoted",
        first_name=first_name,
        instruction=(
            f"Your role on {estate_name} has been updated to "
            f"{role_display}. "
            "Log in to access your new permissions."
        ),
        button_label="Log In",
        button_href=f"{_FRONTEND_BASE_URL}/auth/login",
    )
    await _send(
        _subject(f"You've been promoted to {role_display} on {estate_name}"),
        email,
        body,
    )


async def send_role_demoted_email(
    email: str, first_name: str, new_role: str, estate_name: str
) -> None:
    role_display = new_role.replace("_", " ").title()
    body = _build_email(
        heading="Role Updated",
        first_name=first_name,
        instruction=(
            f"Your role on {estate_name} has been updated to "
            f"{role_display}."
        ),
    )
    await _send(
        _subject(f"Your role on {estate_name} has been updated"),
        email,
        body,
    )


async def send_household_transferred_email(
    email: str, first_name: str, group_label: str = "household"
) -> None:
    label = group_label.lower()
    body = _build_email(
        heading=f"{label.capitalize()} Updated",
        first_name=first_name,
        instruction=(
            f"You have been moved to a new {label} by your administrator. "
            f"Log in to see your updated {label} details."
        ),
    )
    await _send(f"You've been moved to a new {label}", email, body)


async def send_incident_report_email(
    email: str,
    first_name: str,
    incident_title: str,
    estate_name: str,
) -> None:
    body = _build_email(
        heading="New Incident Report",
        first_name=first_name,
        instruction=(
            f'A new incident report titled "{incident_title}" has been '
            f"filed in {estate_name}. Please log in to review it."
        ),
        button_label="View Report",
        button_href=f"{_FRONTEND_BASE_URL}/incidents",
    )
    await _send(_subject(f"New incident report in {estate_name}"), email, body)


async def send_edit_request_reviewed_email(
    email: str,
    first_name: str,
    request_type: str,
    review_status: str,
) -> None:
    status_word = review_status.capitalize()
    body = _build_email(
        heading=f"Edit Request {status_word}",
        first_name=first_name,
        instruction=(
            f"Your request to change your "
            f"{request_type.replace('_', ' ').lower()} "
            f"has been {status_word.lower()} by your administrator."
        ),
    )
    await _send(
        f"Your edit request has been {status_word.lower()}", email, body
    )


async def send_forgot_password_email(
    email: str, first_name: str, reset_url: str
) -> None:
    body = _build_email(
        heading="Reset Your Password",
        first_name=first_name,
        instruction=(
            "We received a request to reset your GatePass password. "
            "Click the button below to set a new password. "
            "This link expires in 24 hours. "
            "If you did not request a password reset, "
            "you can safely ignore this email."
        ),
        button_label="Reset Password",
        button_href=reset_url,
    )
    await _send("Reset your GatePass password", email, body)


async def send_email_verification_email(
    email: str, first_name: str, verification_url: str
) -> None:
    body = _build_email(
        heading="Activate Your Account",
        first_name=first_name,
        instruction=(
            "You're almost there! Confirm your email address "
            "by clicking below, "
            "and we'll guide you through setting your password to unlock "
            "your GatePass account. If you did not create a GatePass "
            "account, you can safely ignore this email."
        ),
        button_label="Activate Your Account",
        button_href=verification_url,
    )
    await _send("Activate your GatePass account", email, body)


async def send_welcome_email(email: str, first_name: str) -> None:
    body = _build_email(
        heading="Welcome to GatePass",
        first_name=first_name,
        instruction=(
            "Your account is now active. Log in to manage visitor "
            "access and stay updated on everything happening in your "
            "community."
        ),
        button_label="Log In to GatePass",
        button_href=f"{_FRONTEND_BASE_URL}/auth/login",
    )
    await _send("Welcome to GatePass, you're all set!", email, body)


async def send_account_closed_email(email: str, first_name: str) -> None:
    body = _build_email(
        heading="Account Closed",
        first_name=first_name,
        instruction=(
            "Your GatePass account has been successfully closed. "
            "We're sorry to see you go."
            "<br><br>"
            "If you'd like to use GatePass again, ask your "
            "administrator to invite you. If you did not request this, "
            "please contact your administrator immediately."
        ),
        instruction_is_html=True,
    )
    await _send("Your GatePass account has been closed", email, body)


async def send_account_deactivated_email(email: str, first_name: str) -> None:
    body = _build_email(
        heading="Account Deactivated",
        first_name=first_name,
        instruction=(
            "Your GatePass account has been deactivated by your administrator. "
            "You will no longer be able to log in. "
            "For more information, please contact your administrator directly."
        ),
    )
    await _send(
        "Your GatePass account has been deactivated",
        email,
        body,
    )


async def send_account_deactivation_scheduled_email(
    email: str, first_name: str, close_date: str
) -> None:
    body = _build_email(
        heading="Account Closure Scheduled",
        first_name=first_name,
        instruction=(
            f"Your GatePass account is scheduled to be closed on "
            f"{close_date}. After this date you will no longer be able to "
            "log in. For more information, please contact your administrator."
        ),
    )
    await _send("Your GatePass account is scheduled for closure", email, body)


async def send_community_deactivated_email(
    email: str, first_name: str, community_label: str = "community"
) -> None:
    label = community_label.lower()
    body = _build_email(
        heading=f"{label.capitalize()} Deactivated",
        first_name=first_name,
        instruction=(
            f"Your {label} has been deactivated by the GatePass platform. "
            "All logins and GatePass activity are currently suspended. "
            "Please contact GatePass support for further information."
        ),
    )
    await _send(f"Your {label} has been deactivated", email, body)


async def send_community_deactivation_scheduled_email(
    email: str,
    first_name: str,
    deactivate_date: str,
    community_label: str = "community",
) -> None:
    label = community_label.lower()
    body = _build_email(
        heading=f"{label.capitalize()} Deactivation Scheduled",
        first_name=first_name,
        instruction=(
            f"Your {label} is scheduled to be deactivated on "
            f"{deactivate_date}. After this date all logins and GatePass "
            "activity will be suspended. Please contact GatePass support "
            "if you have any questions."
        ),
    )
    await _send(f"Your {label} is scheduled for deactivation", email, body)


async def send_community_reactivated_email(
    email: str, first_name: str, community_label: str = "community"
) -> None:
    label = community_label.lower()
    body = _build_email(
        heading=f"{label.capitalize()} Reactivated",
        first_name=first_name,
        instruction=(
            f"Your {label} has been reactivated. "
            "All logins and GatePass activity are now restored."
        ),
        button_label="Log In",
        button_href=f"{_FRONTEND_BASE_URL}/auth/login",
    )
    await _send(f"Your {label} has been reactivated", email, body)


async def send_subscription_grace_period_email(
    email: str, first_name: str
) -> None:
    body = _build_email(
        heading="Subscription Payment Overdue",
        first_name=first_name,
        instruction=(
            "Your GatePass subscription payment is overdue."
            "<br><br>"
            "Your community still has full access for now, but features "
            "will be limited if payment is not received soon. "
            "Please renew your subscription to avoid any interruption."
        ),
        instruction_is_html=True,
        button_label="Renew Subscription",
        button_href=f"{_FRONTEND_BASE_URL}/settings/subscription",
    )
    await _send(
        "Action required: your GatePass subscription payment is overdue",
        email,
        body,
    )


async def send_subscription_expired_email(email: str, first_name: str) -> None:
    body = _build_email(
        heading="Subscription Expired",
        first_name=first_name,
        instruction=(
            "Your GatePass subscription has expired."
            "<br><br>"
            "Your community's access has been downgraded to the free "
            "Access tier. Renew now to restore full access for everyone "
            "in your community."
        ),
        instruction_is_html=True,
        button_label="Renew Subscription",
        button_href=f"{_FRONTEND_BASE_URL}/settings/subscription",
    )
    await _send("Your GatePass subscription has expired", email, body)


async def send_broadcast_email(
    email: str,
    first_name: str,
    title: str,
    message: str,
    sender_name: str | None = None,
) -> None:
    """Send a HIGH-priority broadcast to a recipient via email."""
    from_label = sender_name or "GatePass"
    body = _build_email(
        heading=title,
        first_name=first_name,
        instruction=_text_to_html(message),
        instruction_is_html=True,
    )
    await _send(_subject(f"[{from_label}] {title}"), email, body)


async def send_user_feedback_email(
    *,
    feedback_type: str,
    user_name: str,
    user_email: str,
    estate_name: str,
    rating: int | None = None,
    liked: str | None = None,
    improvement: str | None = None,
    description: str | None = None,
    attachment_url: str | None = None,
) -> None:
    """Send a user-submitted feedback email to the GatePass team."""
    subject = _subject(
        f"[GatePass Feedback] {feedback_type.capitalize()} "
        f"from {user_name}"
    )

    safe_name = _esc(user_name)
    safe_email = _esc(user_email)
    safe_estate = _esc(estate_name)

    if feedback_type == "suggestion":
        star_display = (
            ("★" * rating + "☆" * (5 - rating)) if rating else "Not rated"
        )
        body_lines = [
            f"<b>From:</b> {safe_name} ({safe_email})<br>",
            f"<b>Estate:</b> {safe_estate}<br>",
            "<b>Type:</b> Suggestion<br>",
            f"<b>Rating:</b> {star_display}<br><br>",
        ]
        if liked:
            body_lines.append(
                f"<b>What they liked:</b><br>{_text_to_html(liked)}<br><br>"
            )
        if improvement:
            body_lines.append(
                f"<b>Suggested improvement:</b><br>"
                f"{_text_to_html(improvement)}<br><br>"
            )
    else:
        body_lines = [
            f"<b>From:</b> {safe_name} ({safe_email})<br>",
            f"<b>Estate:</b> {safe_estate}<br>",
            "<b>Type:</b> Issue<br><br>",
        ]
        if description:
            body_lines.append(
                f"<b>Description:</b><br>{_text_to_html(description)}<br><br>"
            )
        if attachment_url:
            body_lines.append(
                f'<b>Screenshot:</b> <a href="{_esc(attachment_url)}">'
                f"View attachment</a><br>"
            )

    instruction = "".join(body_lines)
    html_body = _build_email(
        heading="New User Feedback",
        first_name="Team",
        instruction=instruction,
        instruction_is_html=True,
    )
    await _send(subject, settings.FEEDBACK_RECIPIENT_EMAIL, html_body)


async def send_guest_code_email(
    email: str,
    visitor_name: str,
    code: str,
    valid_until: str,
    additional_note: str | None = None,
) -> None:
    """Send the generated access code directly to a guest's email."""
    # Format the raw UTC timestamp (e.g. "2026-12-01 14:30:00.000+0000")
    # into a human-friendly WAT display.
    try:
        dt = datetime.strptime(
            valid_until, "%Y-%m-%d %H:%M:%S.%f%z"
        ).astimezone(_WAT)
        valid_until_display = dt.strftime("%d %b %Y, %I:%M %p WAT")
    except ValueError:
        valid_until_display = valid_until

    note_block = ""
    if additional_note:
        note_block = (
            f"<br><b>Note from resident:</b> {_text_to_html(additional_note)}"
        )
    details = (
        "You have been invited to visit via GatePass. "
        "Please present the access code below to security on arrival."
        f"<br><br>"
        f"<b>Access Code:</b> {_esc(code)}<br>"
        f"<b>Valid Until:</b> {_esc(valid_until_display)}"
        f"{note_block}"
    )
    body = _build_email(
        heading="Your Access Code",
        first_name=_esc(visitor_name),
        instruction=details,
        instruction_is_html=True,
    )
    await _send(
        _subject("Your GatePass Access Code"),
        email,
        body,
    )


async def dispatch_email(
    notification_type: NotificationType,
    email: str,
    first_name: str,
    metadata: dict,
) -> None:
    """Route a notification type to the right email sender function."""
    if notification_type == NotificationType.LOGIN_NEW_DEVICE:
        await send_login_new_device_email(
            email=email,
            first_name=first_name,
            ip_address=metadata.get("ip_address", "unknown"),
            device_name=metadata.get("device_name", "unknown device"),
            is_2fa_pending=bool(metadata.get("is_2fa_pending")),
        )
    elif notification_type == NotificationType.PASSWORD_CHANGED:
        await send_password_changed_email(
            email=email,
            first_name=first_name,
            ip_address=metadata.get("ip_address"),
            device_name=metadata.get("device_name"),
        )
    elif notification_type == NotificationType.TWO_FA_ENABLED:
        await send_two_fa_enabled_email(
            email=email,
            first_name=first_name,
            ip_address=metadata.get("ip_address"),
            device_name=metadata.get("device_name"),
        )
    elif notification_type == NotificationType.TWO_FA_DISABLED:
        await send_two_fa_disabled_email(
            email=email,
            first_name=first_name,
            ip_address=metadata.get("ip_address"),
            device_name=metadata.get("device_name"),
        )
    elif notification_type == NotificationType.TWO_FA_RECOVERY_USED:
        await send_two_fa_recovery_used_email(
            email=email,
            first_name=first_name,
            ip_address=metadata.get("ip_address"),
            device_name=metadata.get("device_name"),
        )
    elif notification_type == NotificationType.ROLE_PROMOTED:
        await send_role_promoted_email(
            email=email,
            first_name=first_name,
            new_role=metadata.get("new_role", ""),
            estate_name=metadata.get("estate_name", "your community"),
        )
    elif notification_type == NotificationType.ROLE_DEMOTED:
        await send_role_demoted_email(
            email=email,
            first_name=first_name,
            new_role=metadata.get("new_role", ""),
            estate_name=metadata.get("estate_name", "your community"),
        )
    elif notification_type == NotificationType.HOUSEHOLD_TRANSFERRED:
        await send_household_transferred_email(
            email=email,
            first_name=first_name,
            group_label=metadata.get("group_label", "household"),
        )
    elif notification_type == NotificationType.INCIDENT_REPORT_FILED:
        await send_incident_report_email(
            email=email,
            first_name=first_name,
            incident_title=metadata.get("title", "Incident"),
            estate_name=metadata.get("estate_name", "your community"),
        )
    elif notification_type == NotificationType.EDIT_REQUEST_REVIEWED:
        await send_edit_request_reviewed_email(
            email=email,
            first_name=first_name,
            request_type=metadata.get("request_type", "field"),
            review_status=metadata.get("review_status", "reviewed"),
        )
    elif notification_type == NotificationType.FORGOT_PASSWORD:
        await send_forgot_password_email(
            email=email,
            first_name=first_name,
            reset_url=metadata.get("reset_url", _FRONTEND_BASE_URL),
        )
    elif notification_type == NotificationType.EMAIL_VERIFICATION:
        await send_email_verification_email(
            email=email,
            first_name=first_name,
            verification_url=metadata.get(
                "verification_url", _FRONTEND_BASE_URL
            ),
        )
    elif notification_type == NotificationType.WELCOME:
        await send_welcome_email(email=email, first_name=first_name)
    elif notification_type == NotificationType.ACCOUNT_CLOSED:
        await send_account_closed_email(email=email, first_name=first_name)
    elif notification_type == NotificationType.ACCOUNT_DEACTIVATED:
        await send_account_deactivated_email(
            email=email, first_name=first_name
        )
    elif notification_type == NotificationType.ACCOUNT_DEACTIVATION_SCHEDULED:
        await send_account_deactivation_scheduled_email(
            email=email,
            first_name=first_name,
            close_date=metadata.get("close_at", "a scheduled date"),
        )
    elif notification_type == NotificationType.ESTATE_DEACTIVATED:
        await send_community_deactivated_email(
            email=email,
            first_name=first_name,
            community_label=metadata.get("community_label", "community"),
        )
    elif notification_type == NotificationType.ESTATE_DEACTIVATION_SCHEDULED:
        await send_community_deactivation_scheduled_email(
            email=email,
            first_name=first_name,
            deactivate_date=metadata.get("deactivate_at", "a scheduled date"),
            community_label=metadata.get("community_label", "community"),
        )
    elif notification_type == NotificationType.ESTATE_REACTIVATED:
        await send_community_reactivated_email(
            email=email,
            first_name=first_name,
            community_label=metadata.get("community_label", "community"),
        )
    elif notification_type == NotificationType.BROADCAST_HIGH:
        await send_broadcast_email(
            email=email,
            first_name=first_name,
            title=metadata.get("title", "Announcement"),
            message=metadata.get("body", ""),
            sender_name=metadata.get("sender_name"),
        )
    elif notification_type == NotificationType.SUBSCRIPTION_GRACE_PERIOD:
        await send_subscription_grace_period_email(
            email=email, first_name=first_name
        )
    elif notification_type == NotificationType.SUBSCRIPTION_EXPIRED:
        await send_subscription_expired_email(
            email=email, first_name=first_name
        )
    elif notification_type == NotificationType.SUBSCRIPTION_RENEWAL_REMINDER:
        days_left = metadata.get("days_left")
        try:
            days_left = int(days_left)
            day_word = "day" if days_left == 1 else "days"
        except (TypeError, ValueError):
            days_left, day_word = "a few", "days"
        body = _build_email(
            heading="Subscription Renewal Reminder",
            first_name=first_name,
            instruction=(
                f"Your GatePass subscription will renew in "
                f"{days_left} {day_word}. Please ensure your payment method "
                "is up to date to avoid any interruption in service."
            ),
            button_label="Manage Subscription",
            button_href=f"{_FRONTEND_BASE_URL}/settings/subscription",
        )
        await _send("Your GatePass subscription is renewing soon", email, body)
    elif notification_type == NotificationType.AI_GRANT_RENEWAL_REMINDER:
        days_left = metadata.get("days_left")
        try:
            days_left = int(days_left)
            day_word = "day" if days_left == 1 else "days"
        except (TypeError, ValueError):
            days_left, day_word = "a few", "days"
        body = _build_email(
            heading="AI Grant Renewal Reminder",
            first_name=first_name,
            instruction=(
                f"Your GatePass AI grant will renew in "
                f"{days_left} {day_word}. "
                "Please ensure your payment method is up to date to "
                "continue using AI features without interruption."
            ),
            button_label="Manage Subscription",
            button_href=f"{_FRONTEND_BASE_URL}/settings/subscription",
        )
        await _send("Your GatePass AI grant is renewing soon", email, body)
    elif notification_type == NotificationType.AI_GRANT_GRACE_PERIOD:
        body = _build_email(
            heading="AI Grant Payment Overdue",
            first_name=first_name,
            instruction=(
                "Your GatePass AI grant payment is overdue."
                "<br><br>"
                "AI features are still available for now, but they will "
                "be suspended if payment is not received soon. "
                "Please renew to avoid any interruption."
            ),
            instruction_is_html=True,
            button_label="Renew Now",
            button_href=f"{_FRONTEND_BASE_URL}/settings/subscription",
        )
        await _send(
            "Action required: your GatePass AI grant payment is overdue",
            email,
            body,
        )
    elif notification_type == NotificationType.AI_GRANT_EXPIRED:
        body = _build_email(
            heading="AI Grant Expired",
            first_name=first_name,
            instruction=(
                "Your GatePass AI grant has expired. AI features have been "
                "suspended for your community. Renew now to restore access."
            ),
            button_label="Renew Now",
            button_href=f"{_FRONTEND_BASE_URL}/settings/subscription",
        )
        await _send("Your GatePass AI grant has expired", email, body)
    elif notification_type == NotificationType.AI_GRANT_PAYMENT_FAILED:
        body = _build_email(
            heading="AI Grant Payment Failed",
            first_name=first_name,
            instruction=(
                "We were unable to process the payment for your GatePass "
                "AI grant. Please update your payment method to continue "
                "using AI features."
            ),
            button_label="Update Payment Method",
            button_href=f"{_FRONTEND_BASE_URL}/settings/subscription",
        )
        await _send("Payment failed for your GatePass AI grant", email, body)
    elif notification_type == NotificationType.GUEST_CODE_SENT:
        await send_guest_code_email(
            email=email,
            visitor_name=metadata.get("visitor_name", "Guest"),
            code=metadata.get("code", ""),
            valid_until=metadata.get("valid_until", ""),
            additional_note=metadata.get("additional_note"),
        )
    else:
        logger.warning(
            "No email handler for notification type %s", notification_type
        )
