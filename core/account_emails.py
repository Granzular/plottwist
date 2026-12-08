from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse

from .brevo_email import send_via_brevo_api


_EMAIL_CONTENT = {
    "signup": {
        "subject": "Verify your Plottwist email",
        "heading": "Verify your email address",
        "message": "Use this code to verify your email address and finish creating your Plottwist account.",
        "security_note": "If you did not try to create a Plottwist account, you can ignore this email.",
    },
    "reset": {
        "subject": "Reset your Plottwist password",
        "heading": "Reset your password",
        "message": "Use this code to continue with your Plottwist password reset.",
        "security_note": "If you did not request a password reset, you can ignore this email. Your password will not change unless the code is used.",
    },
    "email": {
        "subject": "Confirm your new Plottwist email",
        "heading": "Confirm your new email address",
        "message": "Use this code to confirm the new email address for your Plottwist account.",
        "security_note": "If you did not request this change, ignore this email. Your current email address will remain on your account.",
    },
    "delete": {
        "subject": "Confirm your Plottwist account deletion",
        "heading": "Confirm account deletion",
        "message": "Use this code to confirm the permanent deletion of your Plottwist account.",
        "security_note": "If you did not request account deletion, ignore this email. Your account will remain active unless the code is used.",
    },
}


def _absolute_url(route):
    return f"{settings.SITE_URL.rstrip('/')}{reverse(route)}"


def send_account_code(purpose, email, code):
    content = _EMAIL_CONTENT[purpose]
    context = {
        **content,
        "code": code,
        "expires_in_minutes": 10,
        "site_url": _absolute_url("core:public_home"),
        "contact_url": _absolute_url("core:contact"),
        "privacy_url": _absolute_url("core:privacy"),
        "terms_url": _absolute_url("core:terms"),
        "contact_email": "ayenimichael92@gmail.com",
    }
    text_body = render_to_string("core/emails/account_code.txt", context)
    html_body = render_to_string("core/emails/account_code.html", context)

    if settings.EMAIL_PROVIDER == "brevo_api":
        return send_via_brevo_api(
            subject=content["subject"],
            text_body=text_body,
            html_body=html_body,
            recipient=email,
        )

    message = EmailMultiAlternatives(
        subject=content["subject"],
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[email],
    )
    message.attach_alternative(html_body, "text/html")
    return message.send()
