import json
from email.utils import parseaddr
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


BREVO_EMAIL_URL = "https://api.brevo.com/v3/smtp/email"
BREVO_TIMEOUT_SECONDS = 10


class BrevoAPIError(Exception):
    """Raised when Brevo's transactional email API rejects or cannot send a message."""

    def __init__(self, message, *, status_code=None, provider_code=None):
        super().__init__(message)
        self.status_code = status_code
        self.provider_code = provider_code


def _safe_provider_error(response_body):
    """Extract only Brevo's documented error code/message fields."""
    try:
        data = json.loads(response_body.decode("utf-8", errors="replace"))
    except (TypeError, ValueError):
        return None, "Brevo returned an unreadable error response."

    if not isinstance(data, dict):
        return None, "Brevo returned an unexpected error response."

    code = data.get("code")
    message = data.get("message")
    safe_code = str(code)[:100] if isinstance(code, (str, int)) else None
    safe_message = str(message) if isinstance(message, str) else "Brevo rejected the email request."
    for secret in (
        settings.BREVO_API_KEY,
        settings.MAILERS.get("default", {}).get("OPTIONS", {}).get("username"),
        settings.MAILERS.get("default", {}).get("OPTIONS", {}).get("password"),
    ):
        if secret:
            safe_message = safe_message.replace(secret, "[redacted]")
    return safe_code, safe_message[:500]


def send_via_brevo_api(*, subject, text_body, html_body, recipient):
    api_key = settings.BREVO_API_KEY
    if not api_key:
        raise ImproperlyConfigured("BREVO_API_KEY is required when the Brevo API email gateway is selected.")

    sender_name, sender_email = parseaddr(settings.DEFAULT_FROM_EMAIL)
    if not sender_email:
        raise ImproperlyConfigured("DEFAULT_FROM_EMAIL must contain a valid sender email address.")

    payload = {
        "sender": {
            "name": settings.BREVO_SENDER_NAME or sender_name or "Plottwist",
            "email": sender_email,
        },
        "to": [{"email": recipient}],
        "subject": subject,
        "textContent": text_body,
        "htmlContent": html_body,
    }
    request = Request(
        BREVO_EMAIL_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=BREVO_TIMEOUT_SECONDS) as response:
            if not 200 <= response.status < 300:
                raise BrevoAPIError(f"Brevo API returned HTTP {response.status}.")
            return 1
    except HTTPError as exc:
        provider_code, provider_message = _safe_provider_error(exc.read(4096))
        raise BrevoAPIError(
            f"Brevo API returned HTTP {exc.code}: {provider_message}",
            status_code=exc.code,
            provider_code=provider_code,
        ) from exc
    except URLError as exc:
        # Do not include the underlying reason: it may contain connection details.
        raise BrevoAPIError("Could not connect to the Brevo API.") from exc
