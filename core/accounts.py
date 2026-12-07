from datetime import timedelta

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.models import LogEntry
from django.contrib.auth import SESSION_KEY, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import password_changed, validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from . import account_codes
from .account_forms import (
    CodeForm, DeleteForm, EmailForm, LoginForm, RegistrationForm, ResetCodeForm, UsernameForm,
)
from .db import IdentityLower
from .models import AccountCode, User


Purpose = AccountCode.Purpose
SESSION_PREFIX = "account_code_"
PRIVATE_PURPOSES = {Purpose.EMAIL, Purpose.DELETE}
VERIFY_DESCRIPTIONS = {
    Purpose.SIGNUP: "Enter the code from your email to finish creating your account.",
    Purpose.RESET: "Enter the code from your email and choose a new password.",
    Purpose.EMAIL: "Enter the code sent to your new address to make it your primary email.",
    Purpose.DELETE: "Enter the code from your current email to permanently delete your account.",
}
START_ROUTES = {
    Purpose.SIGNUP: "core:register", Purpose.RESET: "core:password_reset",
    Purpose.EMAIL: "core:change_email", Purpose.DELETE: "core:delete_account",
}


def account_form(request, form, title, button, **context):
    for field in form:
        described_by = field.field.widget.attrs.get("aria-describedby", "").split()
        if field.help_text:
            described_by.append(f"{field.auto_id}_helptext")
        if field.errors:
            described_by.append(f"{field.auto_id}_error")
            field.field.widget.attrs["aria-invalid"] = "true"
        else:
            field.field.widget.attrs.pop("aria-invalid", None)
        if described_by:
            field.field.widget.attrs["aria-describedby"] = " ".join(dict.fromkeys(described_by))

    return render(request, "core/account/form.html", {
        "form": form, "title": title, "button": button, **context,
    })


def _next_url(request):
    destination = request.POST.get("next") or request.GET.get("next") or ""
    if url_has_allowed_host_and_scheme(
        destination, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
    ):
        return destination
    return ""


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def sign_in(request):
    if request.user.is_authenticated:
        return redirect("core:profile")
    destination = _next_url(request)
    form = LoginForm(request, request.POST if request.method == "POST" else None)
    if request.method == "POST":
        identifier = request.POST.get("username", "").strip()
        if len(identifier) <= 254 and account_codes.allow_password_login(request, identifier):
            if form.is_valid():
                login(request, form.get_user())
                return redirect(destination or "core:profile")
        else:
            form = LoginForm(request, initial={"username": identifier[:254]})
            return account_form(
                request, form, "Sign in", "Sign in", login_page=True,
                google=settings.GOOGLE_OAUTH_ENABLED, destination=destination,
                error="Sign-in is temporarily unavailable. Try again shortly.",
            )
    return account_form(
        request, form, "Sign in", "Sign in", login_page=True,
        google=settings.GOOGLE_OAUTH_ENABLED, destination=destination,
    )


@never_cache
@require_POST
def sign_out(request):
    logout(request)
    messages.success(request, "You’re signed out.")
    return redirect("core:login")


def _issue(request, purpose, email, *, user=None, payload=None, replaces=None):
    challenge, sent = account_codes.send_code(
        purpose, email, account_codes.request_ip(request), user=user,
        payload=payload, replaces=replaces,
    )
    request.session[SESSION_PREFIX + purpose] = str(challenge.pk)
    if sent:
        messages.success(request, "Check your email for a verification code.")
    else:
        messages.error(request, "The code couldn’t be sent. Try resending in a minute.")
    return redirect("core:verify_account_code", purpose=purpose)


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("core:profile")
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            return _issue(
                request, Purpose.SIGNUP, form.cleaned_data["email"],
                payload={
                    "username": form.cleaned_data["username"],
                    "password": make_password(form.cleaned_data["password1"]),
                },
            )
        except account_codes.CodeError as error:
            form.add_error(None, str(error))
    return account_form(
        request, form, "Create an account", "Send verification code",
        google=settings.GOOGLE_OAUTH_ENABLED,
    )


def _snapshot(user):
    return {"email": user.email, "auth": user.get_session_auth_hash()} if user else {}


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def password_reset(request):
    initial = {"email": request.user.email} if request.user.is_authenticated else None
    form = EmailForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        user = User.objects._matching_identifier(email).filter(is_active=True).first()
        try:
            # An inbox receives the same kind of message regardless of account state.
            return _issue(
                request, Purpose.RESET, user.email if user else email,
                user=user, payload=_snapshot(user),
            )
        except account_codes.CodeError as error:
            form.add_error(None, str(error))
    return account_form(request, form, "Reset your password", "Send reset code")


@never_cache
@login_required
def profile(request):
    return render(request, "core/account/profile.html")


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def change_username(request):
    form = UsernameForm(
        request.POST if request.method == "POST" else None,
        initial={"username": request.user.username},
    )
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                User.objects.filter(pk=request.user.pk).update(username=form.cleaned_data["username"])
        except IntegrityError:
            form.add_error("username", "That username is unavailable.")
        else:
            messages.success(request, "Username updated.")
            return redirect("core:profile")
    return account_form(request, form, "Change username", "Save username")


@never_cache
@login_required
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def change_password(request):
    if not request.user.has_usable_password():
        return redirect("core:password_reset")
    form = PasswordChangeForm(request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if not account_codes.allow("password-change", request.user.pk, 12, timedelta(minutes=15)):
            form = PasswordChangeForm(request.user)
            return account_form(
                request, form, "Change password", "Save password",
                error="Too many attempts. Try again shortly.",
            )
        if form.is_valid():
            with transaction.atomic():
                # Update the credential only if it still matches the one checked by the form.
                current_password = request.user.password
                request.user.set_password(form.cleaned_data["new_password1"])
                changed = User.objects.filter(pk=request.user.pk, password=current_password).update(
                    password=request.user.password,
                )
                if changed:
                    password_changed(form.cleaned_data["new_password1"], request.user)
            if changed:
                update_session_auth_hash(request, request.user)
                messages.success(
                    request, "Password updated. Other sessions will need to sign in again.",
                )
                return redirect("core:profile")
            return redirect("core:login")
    return account_form(request, form, "Change password", "Save password")


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def change_email(request):
    form = EmailForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        if email.lower() == request.user.email.lower():
            form.add_error("email", "Enter a different email address.")
        else:
            try:
                return _issue(
                    request, Purpose.EMAIL, email, user=request.user,
                    payload=_snapshot(request.user),
                )
            except account_codes.CodeError as error:
                form.add_error(None, str(error))
    return account_form(
        request, form, "Change email address", "Send verification code",
        description="Your current email stays in place until you verify the new address.",
    )


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def delete_account(request):
    form = DeleteForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            return _issue(
                request, Purpose.DELETE, request.user.email, user=request.user,
                payload=_snapshot(request.user),
            )
        except account_codes.CodeError as error:
            form.add_error(None, str(error))
    return account_form(
        request, form, "Delete account", "Send confirmation code",
        description="Deleting your account is permanent. We’ll send a code to your current email.",
        danger=True,
    )


def _verified_email(user):
    EmailAddress.objects.filter(user=user).delete()
    EmailAddress.objects.create(user=user, email=user.email.lower(), primary=True, verified=True)


def _user_for_code(challenge):
    user = User.objects.select_for_update().filter(pk=challenge.user_id, is_active=True).first()
    if (
        not user
        or user.email != challenge.payload.get("email")
        or not constant_time_compare(user.get_session_auth_hash(), challenge.payload.get("auth", ""))
    ):
        raise ValidationError("This request is no longer available. Start again.")
    return user


@sensitive_variables("challenge", "form", "password")
def _finish(challenge, form):
    if challenge.purpose == Purpose.SIGNUP:
        user = User.objects.create(
            username=challenge.payload["username"],
            email=User.objects.normalize_email(challenge.email),
            password=challenge.payload["password"],
        )
        _verified_email(user)
        return "Your email is verified. You can sign in."

    user = _user_for_code(challenge)
    if challenge.purpose == Purpose.RESET:
        password = form.cleaned_data["password1"]
        validate_password(password, user)
        user.set_password(password)
        user.save(update_fields=["password"])
        return "Password reset. Sign in with your new password."
    if challenge.purpose == Purpose.EMAIL:
        user.email = User.objects.normalize_email(challenge.email)
        user.save(update_fields=["email"])
        _verified_email(user)
        return "Email address updated."

    # Account codes and allauth records cascade. Workspace results have only
    # browser-session owners and follow their separate expiration policy.
    user_id = str(user.pk)
    pending = AccountCode.objects.filter(user__isnull=True)
    pending.alias(email_lower=IdentityLower("email")).filter(
        email_lower=IdentityLower(models.Value(user.email))
    ).delete()
    LogEntry.objects.filter(
        content_type__app_label=User._meta.app_label,
        content_type__model=User._meta.model_name,
        object_id=user_id,
    ).delete()
    user.delete()
    owned_sessions = [
        session.pk for session in Session.objects.iterator()
        if session.get_decoded().get(SESSION_KEY) == user_id
    ]
    Session.objects.filter(pk__in=owned_sessions).delete()
    return "Your account has been deleted."


def _challenge(request, purpose):
    if purpose not in Purpose.values:
        raise Http404
    identifier = request.session.get(SESSION_PREFIX + purpose)
    challenge = AccountCode.objects.filter(pk=identifier, purpose=purpose).first()
    if purpose in PRIVATE_PURPOSES and (
        not request.user.is_authenticated or (challenge and challenge.user_id != request.user.pk)
    ):
        return None
    # Older requests with this payload sent the code to the current address.
    if purpose == Purpose.EMAIL and challenge and "new_email" in challenge.payload:
        return None
    return challenge


@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def verify(request, purpose):
    challenge = _challenge(request, purpose)
    if purpose in PRIVATE_PURPOSES and not request.user.is_authenticated:
        return redirect("core:login")
    if not challenge:
        messages.error(request, "Start a new verification request.")
        return redirect(START_ROUTES[purpose])

    form_class = ResetCodeForm if purpose == Purpose.RESET else CodeForm
    form = form_class(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            result = account_codes.consume(
                challenge, form.cleaned_data["code"], account_codes.request_ip(request),
                lambda verified: _finish(verified, form),
            )
        except (account_codes.CodeError, ValidationError) as error:
            form.add_error(None, str(error) if isinstance(error, account_codes.CodeError) else error)
        except IntegrityError:
            form.add_error(None, "Those account details are unavailable. Start a new request.")
        else:
            if purpose == Purpose.DELETE or (
                purpose == Purpose.RESET and challenge.user_id == request.user.pk
            ):
                logout(request)
            messages.success(request, result)
            return redirect("core:profile" if purpose == Purpose.EMAIL else "core:login")
    return account_form(
        request, form, Purpose(purpose).label,
        "Delete account permanently" if purpose == Purpose.DELETE else "Verify code",
        description=VERIFY_DESCRIPTIONS[purpose], resend_purpose=purpose,
        danger=purpose == Purpose.DELETE,
    )


@never_cache
@require_POST
def resend(request, purpose):
    challenge = _challenge(request, purpose)
    if purpose in PRIVATE_PURPOSES and not request.user.is_authenticated:
        return redirect("core:login")
    if (
        not challenge or challenge.used_at
        or challenge.expires_at <= timezone.now() - timedelta(minutes=20)
    ):
        messages.error(request, "Start a new verification request.")
        return redirect(START_ROUTES[purpose])
    try:
        return _issue(
            request, purpose, challenge.email, user=challenge.user,
            payload=challenge.payload, replaces=challenge.pk,
        )
    except account_codes.CodeError as error:
        messages.error(request, str(error))
        return redirect("core:verify_account_code", purpose=purpose)
