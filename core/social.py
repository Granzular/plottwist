from datetime import timedelta
from secrets import token_hex

from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.providers.base import AuthProcess
from allauth.socialaccount.providers.google.views import oauth2_callback, oauth2_login
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .account_codes import allow, request_ip
from .models import User


class GoogleAccountAdapter(DefaultSocialAccountAdapter):
    def populate_user(self, request, sociallogin, data):
        sociallogin.account.extra_data = {}
        super().populate_user(request, sociallogin, {"email": data.get("email", "")})

    def on_authentication_error(self, request, provider, **kwargs):
        messages.error(
            request, "Google sign-in couldn’t be completed. Try again or sign in with your password.",
        )
        raise ImmediateHttpResponse(redirect("core:login"))

    def pre_social_login(self, request, sociallogin):
        if (
            sociallogin.account.provider != "google"
            or sociallogin.state.get("process", AuthProcess.LOGIN) != AuthProcess.LOGIN
            or request.user.is_authenticated
        ):
            raise ImmediateHttpResponse(redirect("core:profile"))
        email = next(
            (
                address.email for address in sociallogin.email_addresses
                if address.primary and address.verified
            ),
            "",
        )
        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, "Google must verify your email address before you can sign in.")
            raise ImmediateHttpResponse(redirect("core:login"))
        if sociallogin.is_existing:
            if not sociallogin.user.is_active:
                self.on_authentication_error(request, sociallogin.provider)
            return
        if User.objects._matching_identifier(email).exists():
            self._existing_account(request)

        # Django-Allauth completes the session login after this hook. Save the
        # verified address and Google subject together with the new local user.
        sociallogin.user.username = f"member-{token_hex(8)}"
        sociallogin.user.email = User.objects.normalize_email(email)
        try:
            with transaction.atomic():
                sociallogin.save(request)
        except IntegrityError:
            self._existing_account(request)

    def _existing_account(self, request):
        messages.error(request, "Use the sign-in method you originally used for this account.")
        raise ImmediateHttpResponse(redirect("core:login"))


@never_cache
@require_POST
def google_login(request):
    if not settings.GOOGLE_OAUTH_ENABLED:
        raise Http404
    if request.user.is_authenticated:
        return redirect("core:profile")
    if request.GET or request.POST.keys() - {"csrfmiddlewaretoken", "next"}:
        return redirect("core:login")
    if not allow("google-start", request_ip(request), 25, timedelta(minutes=15)):
        messages.error(request, "Google sign-in is temporarily unavailable. Try again shortly.")
        return redirect("core:login")
    return oauth2_login(request)


@never_cache
@require_GET
def google_callback(request):
    if not settings.GOOGLE_OAUTH_ENABLED:
        raise Http404
    return oauth2_callback(request)
