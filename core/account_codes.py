import logging
import re
import secrets
from datetime import timedelta
from ipaddress import ip_address

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.debug import sensitive_variables

from .account_emails import send_account_code
from .models import AccountCode, AccountThrottle, User


CODE_LIFETIME = timedelta(minutes=10)
RESEND_COOLDOWN = timedelta(seconds=60)
MAX_ATTEMPTS = 5
logger = logging.getLogger(__name__)
_EMAIL_ADDRESS = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")


def _safe_email_error(error):
    """Return useful transport diagnostics without logging addresses or credentials."""
    message = str(error)
    options = settings.MAILERS.get("default", {}).get("OPTIONS", {})
    for secret in (
        options.get("username"), options.get("password"), settings.BREVO_API_KEY,
    ):
        if secret:
            message = message.replace(secret, "[redacted]")
    message = _EMAIL_ADDRESS.sub("[redacted-email]", message)
    return message[:500]


def request_ip(request):
    peer = request.META.get("REMOTE_ADDR", "")
    trusted = settings.ACCOUNT_TRUSTED_PROXY_IPS
    if peer not in trusted:
        return peer
    for value in reversed(request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")):
        try:
            address = str(ip_address(value.strip()))
        except ValueError:
            return peer
        if address not in trusted:
            return address
    return peer


def fingerprint(scope, value):
    return salted_hmac(f"plottwist.{scope}", str(value), algorithm="sha256").hexdigest()


def allow(scope, value, limit, interval):
    key = fingerprint(scope, value)
    now = timezone.now()
    buckets = AccountThrottle.objects.filter(pk=key)
    with transaction.atomic():
        AccountThrottle.objects.bulk_create(
            [AccountThrottle(key=key, expires_at=now + interval)],
            ignore_conflicts=True,
        )
        buckets.filter(expires_at__lte=now).update(count=0, expires_at=now + interval)
        return bool(buckets.filter(count__lt=limit).update(count=F("count") + 1))


def allow_password_login(request, identifier):
    interval = timedelta(minutes=15)
    if not allow("login-ip", request_ip(request), 50, interval):
        return False
    user = User.objects._matching_identifier(identifier).only("pk").first()
    key = f"user:{user.pk}" if user else f"identifier:{identifier.lower()}"
    return allow("login-identity", key, 12, interval)


class CodeError(Exception):
    pass


def cleanup():
    now = timezone.now()
    expired = AccountCode.objects.filter(expires_at__lte=now)
    expired.filter(expires_at__lte=now - timedelta(minutes=20)).exclude(
        payload={}, digest="",
    ).update(payload={}, digest="")
    expired.filter(expires_at__lte=now - timedelta(days=1)).delete()
    AccountThrottle.objects.filter(expires_at__lte=now).delete()


@sensitive_variables("code", "email", "payload", "challenge")
def send_code(purpose, email, ip, *, user=None, payload=None, replaces=None):
    hour = timedelta(hours=1)
    target = f"{purpose}:{email.lower()}"
    if (
        not allow("code-send-ip", ip, 30, hour)
        or not allow("code-send-cooldown", target, 1, RESEND_COOLDOWN)
        or not allow("code-send-email", target, 8, hour)
    ):
        raise CodeError("Please wait before requesting another code.")

    cleanup()
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = AccountCode(
        purpose=purpose, email=email, user=user, payload=payload or {},
        expires_at=timezone.now() + CODE_LIFETIME,
    )
    challenge.digest = fingerprint(f"code.{challenge.pk}", code)
    with transaction.atomic():
        if replaces and not AccountCode.objects.filter(
            pk=replaces, used_at__isnull=True,
        ).update(used_at=timezone.now(), digest="", payload={}):
            raise CodeError("This request is no longer available.")
        challenge.save()
    delivery_error_logged = False
    try:
        sent = send_account_code(purpose, email, code)
    except Exception as exc:
        provider_code = (
            getattr(exc, "smtp_code", None)
            or getattr(exc, "provider_code", None)
            or getattr(exc, "status_code", None)
            or getattr(exc, "code", None)
        )
        logger.error(
            "Account-code email delivery failed",
            extra={
                "purpose": purpose,
                "email_provider": settings.EMAIL_PROVIDER,
                "exception_type": type(exc).__name__,
                "provider_code": provider_code,
                "error": _safe_email_error(exc),
            },
        )
        sent = 0
        delivery_error_logged = True
    if not sent:
        if not delivery_error_logged:
            logger.error(
                "Account-code email provider did not accept the message",
                extra={
                    "purpose": purpose,
                    "email_provider": settings.EMAIL_PROVIDER,
                    "exception_type": "-",
                    "provider_code": "-",
                    "error": "Email backend returned 0; no exception was raised.",
                },
            )
        AccountCode.objects.filter(pk=challenge.pk).update(digest="", payload={})
    else:
        logger.info(
            "Account-code email accepted by provider",
            extra={
                "purpose": purpose,
                "email_provider": settings.EMAIL_PROVIDER,
                "exception_type": "-",
                "provider_code": "-",
                "error": "-",
            },
        )
    return challenge, bool(sent)


@sensitive_variables("challenge", "code")
def consume(challenge, code, ip, complete):
    if challenge.used_at:
        raise CodeError("This code has already been used.")
    if challenge.expires_at <= timezone.now():
        raise CodeError("This code has expired. Request another code.")
    hour = timedelta(hours=1)
    target = f"{challenge.purpose}:{challenge.email.lower()}"
    if (
        not allow("code-verify-ip", ip, 80, hour)
        or not allow("code-verify-email", target, 20, hour)
    ):
        raise CodeError("Too many attempts. Try again later.")

    valid_rows = AccountCode.objects.filter(
        pk=challenge.pk, used_at__isnull=True, expires_at__gt=timezone.now(),
    )
    if not valid_rows.filter(attempts__lt=MAX_ATTEMPTS).update(attempts=F("attempts") + 1):
        challenge.refresh_from_db()
        if challenge.used_at:
            raise CodeError("This code has already been used.")
        if challenge.expires_at <= timezone.now():
            raise CodeError("This code has expired. Request another code.")
        raise CodeError("Too many attempts. Request another code.")
    if not constant_time_compare(challenge.digest, fingerprint(f"code.{challenge.pk}", code)):
        raise CodeError("Invalid code. Check the email and try again.")

    with transaction.atomic():
        if not valid_rows.filter(digest=challenge.digest, expires_at__gt=timezone.now()).update(
            used_at=timezone.now(), digest="", payload={},
        ):
            raise CodeError("This code is no longer available. Request another code.")
        return complete(challenge)
