import logging
import re
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialToken
from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.models import Session
from django.core import mail
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from config.log_filters import RedactOAuthCallback

from .account_codes import MAX_ATTEMPTS, fingerprint
from .models import AccountCode, AccountThrottle, User
from .test_public import TEST_STORAGES


PASSWORD = "Circuit-Harbor-7395!"
NEW_PASSWORD = "New-Spectrum-8441!"
TEST_MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}


@override_settings(
    STORAGES=TEST_STORAGES, MAILERS=TEST_MAILERS,
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class AccountTests(TestCase):
    def endpoint(self, name, **kwargs):
        return reverse(f"core:{name}", kwargs=kwargs)

    def code_url(self, purpose):
        return self.endpoint("verify_account_code", purpose=purpose)

    def email_code(self):
        return re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()

    def challenge(self, purpose, client=None):
        return AccountCode.objects.get(pk=(client or self.client).session[f"account_code_{purpose}"])

    def register(self, client=None, **fields):
        return (client or self.client).post(self.endpoint("register"), {
            "email": "New.Student@example.com", "username": "NewStudent",
            "password1": PASSWORD, "password2": PASSWORD, **fields,
        })

    def make_user(self, username="Student", email="student@example.com"):
        return User.objects.create_user(username=username, email=email, password=PASSWORD)

    def test_registration_requires_email_proof_and_rejects_code_reuse(self):
        with patch("core.account_codes.secrets.randbelow", return_value=123):
            response = self.register()
        self.assertRedirects(response, self.code_url("signup"))
        challenge = self.challenge("signup")
        self.assertEqual(self.email_code(), "000123")
        self.assertEqual(challenge.digest, fingerprint(f"code.{challenge.pk}", "000123"))
        self.assertNotIn(PASSWORD, str(challenge.payload))
        self.assertFalse(User.objects.exists())
        login = self.client.post(self.endpoint("login"), {
            "username": "NewStudent", "password": PASSWORD,
        })
        self.assertContains(login, "didn’t match")
        self.assertContains(self.client.post(self.code_url("signup"), {"code": "000124"}), "Invalid code")
        self.assertRedirects(
            self.client.post(self.code_url("signup"), {"code": "000123"}), self.endpoint("login"),
        )
        user = User.objects.get()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertTrue(EmailAddress.objects.filter(user=user, verified=True, primary=True).exists())
        self.assertContains(
            self.client.post(self.code_url("signup"), {"code": "000123"}), "already been used",
        )
        challenge.refresh_from_db()
        self.assertEqual(challenge.payload, {})
        self.assertEqual(challenge.digest, "")

    def test_registration_validates_all_fields_before_sending(self):
        invalid = self.register(email="bad-address", username="bad@name", password2="bad")
        self.assertEqual(set(invalid.context["form"].errors), {"email", "username", "password2"})
        self.assertEqual(len(mail.outbox), 0)

    def test_field_errors_are_associated_with_their_inputs(self):
        response = self.register(email="not-an-email")
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(response, 'aria-describedby="id_email_error"')
        self.assertContains(response, 'id="id_email_error"')

    def test_duplicate_requests_share_public_response_and_database_settles_conflicts(self):
        other = Client()
        self.assertRedirects(
            self.register(email="first@example.com"), self.code_url("signup"),
        )
        first_code = self.email_code()
        self.assertRedirects(
            self.register(other, email="second@example.com", username="NEWSTUDENT"),
            self.code_url("signup"),
        )
        other_code = self.email_code()
        self.client.post(self.code_url("signup"), {"code": first_code})
        self.assertContains(
            other.post(self.code_url("signup"), {"code": other_code}), "details are unavailable",
        )
        self.assertEqual(User.objects.count(), 1)
        AccountThrottle.objects.filter(
            pk=fingerprint("code-send-cooldown", "signup:first@example.com")
        ).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertRedirects(
            self.register(other, email="FIRST@EXAMPLE.COM", username="Unclaimed"),
            self.code_url("signup"),
        )
        self.assertContains(
            other.post(self.code_url("signup"), {"code": self.email_code()}), "details are unavailable",
        )
        self.assertEqual(User.objects.count(), 1)

    def test_code_is_browser_and_purpose_bound(self):
        self.register()
        code = self.email_code()
        self.assertRedirects(Client().post(self.code_url("signup"), {"code": code}), self.endpoint("register"))
        self.assertRedirects(self.client.post(self.code_url("reset"), {"code": code}), self.endpoint("password_reset"))
        self.assertFalse(User.objects.exists())

    def test_expiry_attempt_limits_resend_and_delivery_failure(self):
        self.register()
        original = self.challenge("signup")
        correct = self.email_code()
        wrong = "999999" if correct != "999999" else "000000"
        for _ in range(MAX_ATTEMPTS):
            self.assertContains(self.client.post(self.code_url("signup"), {"code": wrong}), "Invalid code")
        self.assertContains(
            self.client.post(self.code_url("signup"), {"code": correct}), "Too many attempts",
        )
        resend = self.endpoint("resend_account_code", purpose="signup")
        self.assertContains(self.client.post(resend, follow=True), "Please wait")
        self.assertEqual(len(mail.outbox), 1)
        AccountCode.objects.filter(pk=original.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertContains(
            self.client.post(self.code_url("signup"), {"code": correct}), "expired",
        )
        AccountThrottle.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        with patch("core.account_codes.send_account_code", side_effect=OSError("private transport details")):
            self.assertContains(self.client.post(resend, follow=True), "couldn’t be sent")
        self.assertFalse(self.challenge("signup").digest)
        original.refresh_from_db()
        self.assertIsNotNone(original.used_at)
        self.assertFalse(User.objects.exists())

    def test_login_by_username_and_email_and_logout(self):
        user = self.make_user()
        for username in ("STUDENT", "STUDENT@example.COM"):
            self.assertRedirects(self.client.post(self.endpoint("login"), {
                "username": username, "password": PASSWORD, "next": "https://invalid.example/",
            }), self.endpoint("profile"))
            self.assertEqual(self.client.session[SESSION_KEY], str(user.pk))
            self.assertEqual(self.client.get(self.endpoint("logout")).status_code, 405)
            self.assertRedirects(self.client.post(self.endpoint("logout")), self.endpoint("login"))
            self.assertNotIn(SESSION_KEY, self.client.session)

    def test_login_throttle_spans_both_identifiers(self):
        self.make_user()
        for count in range(12):
            identifier = "student" if count % 2 == 0 else "student@example.com"
            response = self.client.post(self.endpoint("login"), {"username": identifier, "password": "wrong"})
            self.assertContains(response, "didn’t match")
        self.assertContains(self.client.post(self.endpoint("login"), {
            "username": "STUDENT", "password": PASSWORD,
        }), "temporarily unavailable")
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_reset_preserves_public_response_and_invalidates_other_sessions(self):
        user = self.make_user()
        other = Client()
        other.force_login(user)
        self.assertRedirects(
            self.client.post(self.endpoint("password_reset"), {"email": "STUDENT@example.com"}),
            self.code_url("reset"),
        )
        code = self.email_code()
        self.assertEqual(mail.outbox[-1].to, [user.email])
        anonymous = Client()
        self.assertRedirects(
            anonymous.post(self.endpoint("password_reset"), {"email": "unknown@example.com"}),
            self.code_url("reset"),
        )
        self.assertEqual(mail.outbox[-1].subject, mail.outbox[-2].subject)
        response = self.client.post(self.code_url("reset"), {
            "code": code, "password1": "password", "password2": "password",
        })
        self.assertContains(response, "too common")
        self.assertRedirects(self.client.post(self.code_url("reset"), {
            "code": code, "password1": NEW_PASSWORD, "password2": NEW_PASSWORD,
        }), self.endpoint("login"))
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))
        self.assertEqual(other.get(self.endpoint("profile")).status_code, 302)

    def test_password_change_preserves_current_session(self):
        user = self.make_user()
        other = Client()
        other.force_login(user)
        self.client.force_login(user)
        self.assertRedirects(self.client.post(self.endpoint("change_password"), {
            "old_password": PASSWORD, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD,
        }), self.endpoint("profile"))
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))
        self.assertContains(self.client.get(self.endpoint("profile")), user.email)
        self.assertEqual(other.get(self.endpoint("profile")).status_code, 302)

    def test_username_and_email_changes_enforce_database_uniqueness(self):
        user = self.make_user()
        self.make_user("Tutor", "tutor@example.com")
        self.client.force_login(user)
        self.assertContains(self.client.post(self.endpoint("change_username"), {"username": "TUTOR"}), "unavailable")
        self.assertRedirects(
            self.client.post(self.endpoint("change_username"), {"username": "Updated"}), self.endpoint("profile"),
        )
        self.assertRedirects(
            self.client.post(self.endpoint("change_email"), {"email": "TUTOR@example.com"}), self.code_url("email"),
        )
        self.assertContains(self.client.post(self.code_url("email"), {"code": self.email_code()}), "unavailable")
        self.assertRedirects(
            self.client.post(self.endpoint("change_email"), {"email": "updated@example.com"}), self.code_url("email"),
        )
        self.assertEqual(mail.outbox[-1].to, ["updated@example.com"])
        user.refresh_from_db()
        self.assertEqual(user.email, "student@example.com")
        self.assertEqual(user.username, "Updated")
        self.assertRedirects(self.client.post(self.code_url("email"), {
            "code": self.email_code(),
        }), self.endpoint("profile"))
        user.refresh_from_db()
        self.assertEqual(user.email, "updated@example.com")
        self.assertEqual(EmailAddress.objects.get(user=user, verified=True).email, user.email)

    def test_email_change_sends_only_to_the_new_inbox_for_an_older_session(self):
        user = self.make_user()
        self.client.force_login(user)
        session = self.client.session
        session["account_authenticated_at"] = int(timezone.now().timestamp()) - 901
        session.save()
        self.assertRedirects(
            self.client.post(self.endpoint("change_email"), {"email": "updated@example.com"}),
            self.code_url("email"),
        )
        self.assertEqual([message.to for message in mail.outbox], [["updated@example.com"]])
        self.assertEqual(User.objects.get(pk=user.pk).email, user.email)
        self.assertRedirects(
            self.client.post(self.code_url("email"), {"code": self.email_code()}), self.endpoint("profile"),
        )
        self.assertEqual(User.objects.get(pk=user.pk).email, "updated@example.com")

    def test_pending_current_inbox_code_requires_a_new_email_change_request(self):
        user = self.make_user()
        self.client.force_login(user)
        challenge = AccountCode(
            purpose="email", user=user, email=user.email,
            payload={
                "email": user.email, "auth": user.get_session_auth_hash(),
                "new_email": "updated@example.com",
            },
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        challenge.digest = fingerprint(f"code.{challenge.pk}", "012345")
        challenge.save()
        session = self.client.session
        session["account_code_email"] = str(challenge.pk)
        session.save()
        change_url = self.endpoint("change_email")
        self.assertRedirects(
            self.client.post(self.code_url("email"), {"code": "012345"}), change_url,
        )
        self.assertRedirects(
            self.client.post(self.endpoint("resend_account_code", purpose="email")), change_url,
        )
        self.assertEqual(User.objects.get(pk=user.pk).email, user.email)
        self.assertEqual(len(mail.outbox), 0)

    def test_delete_requires_confirmation_and_removes_account_relationships(self):
        user = self.make_user()
        unrelated = self.make_user("Tutor", "tutor@example.com")
        other, unrelated_client = Client(), Client()
        other.force_login(user)
        unrelated_client.force_login(unrelated)
        self.client.force_login(user)
        social = SocialAccount.objects.create(user=user, provider="google", uid="deleted-google-subject")
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        self.assertContains(self.client.post(self.endpoint("delete_account"), {}), "This field is required")
        self.assertEqual(len(mail.outbox), 0)
        other_key = other.session.session_key
        self.assertRedirects(
            self.client.post(self.endpoint("delete_account"), {"confirm": "on"}), self.code_url("delete"),
        )
        self.assertEqual(mail.outbox[-1].to, [user.email])
        self.assertTrue(User.objects.filter(pk=user.pk).exists())
        self.assertRedirects(
            self.client.post(self.code_url("delete"), {"code": self.email_code()}), self.endpoint("login"),
        )
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
        self.assertFalse(AccountCode.objects.filter(user_id=user.pk).exists())
        self.assertFalse(SocialAccount.objects.filter(pk=social.pk).exists())
        self.assertFalse(EmailAddress.objects.filter(email=user.email).exists())
        self.assertFalse(Session.objects.filter(pk=other_key).exists())
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(unrelated_client.get(self.endpoint("profile")).status_code, 200)

    def test_protected_routes_and_csrf(self):
        for name in ("profile", "change_username", "change_email", "change_password", "delete_account"):
            result = self.client.get(self.endpoint(name))
            self.assertEqual(result.status_code, 302)
            self.assertIn(self.endpoint("login"), result.url)
        csrf = Client(enforce_csrf_checks=True)
        for name in ("register", "login", "logout", "password_reset"):
            self.assertEqual(csrf.post(self.endpoint(name)).status_code, 403)
        self.assertEqual(csrf.post(self.code_url("signup")).status_code, 403)


@override_settings(
    STORAGES=TEST_STORAGES, GOOGLE_OAUTH_ENABLED=True,
    SOCIALACCOUNT_PROVIDERS={"google": {
        "APPS": [{"client_id": "test-client", "secret": "test-secret"}],
        "OAUTH_PKCE_ENABLED": True, "SCOPE": ["openid", "email"],
    }},
)
class GoogleAccountTests(TestCase):
    def google_callback(self, *, verified=True, subject="google-subject", email="google@example.com"):
        response = self.client.post(reverse("google_login"))
        self.assertEqual(response.status_code, 302)
        oauth = parse_qs(urlsplit(response.url).query)
        self.assertEqual(oauth["code_challenge_method"], ["S256"])
        with (
            patch("allauth.socialaccount.providers.oauth2.client.OAuth2Client.get_access_token", return_value={
                "access_token": "fake-token", "id_token": "fake-id-token",
            }),
            patch("allauth.socialaccount.providers.google.views.GoogleOAuth2Adapter._decode_id_token", return_value={
                "sub": subject, "email": email, "email_verified": verified,
                "given_name": "Private name", "picture": "https://example.com/picture",
            }),
        ):
            return self.client.get(reverse("google_callback"), {"code": "fake-code", "state": oauth["state"][0]})

    def test_verified_google_account_can_register_and_sign_in(self):
        self.assertRedirects(self.google_callback(), reverse("core:profile"))
        user = User.objects.get(email="google@example.com")
        self.assertFalse(user.has_usable_password())
        self.assertFalse(AccountCode.objects.exists())
        self.assertTrue(EmailAddress.objects.get(user=user).verified)
        self.assertEqual(SocialAccount.objects.get(user=user).extra_data, {})
        self.assertFalse(SocialToken.objects.exists())
        self.client.post(reverse("core:logout"))
        self.assertRedirects(self.google_callback(), reverse("core:profile"))
        self.assertEqual(self.client.session[SESSION_KEY], str(user.pk))
        self.assertEqual(User.objects.count(), 1)

    def test_unverified_google_address_cannot_register_or_sign_in(self):
        self.assertRedirects(self.google_callback(verified=False), reverse("core:login"))
        self.assertFalse(User.objects.exists())
        self.assertRedirects(self.google_callback(), reverse("core:profile"))
        self.client.post(reverse("core:logout"))
        self.assertRedirects(self.google_callback(verified=False), reverse("core:login"))
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_existing_password_account_is_never_auto_linked(self):
        User.objects.create_user(username="Existing", email="GOOGLE@example.com", password=PASSWORD)
        self.assertRedirects(self.google_callback(), reverse("core:login"))
        self.assertFalse(SocialAccount.objects.exists())
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_google_requires_csrf_and_valid_callback_state(self):
        self.assertEqual(self.client.get(reverse("google_login")).status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post(reverse("google_login")).status_code, 403)
        self.assertRedirects(self.client.get(reverse("google_callback"), {
            "code": "fake-code", "state": "fake-state",
        }), reverse("core:login"))
        self.assertFalse(User.objects.exists())


class OAuthLoggingTests(SimpleTestCase):
    def test_callback_query_is_removed_from_request_logs(self):
        entry = logging.LogRecord(
            "django.server", logging.INFO, "", 0, '"%s" %s',
            ("GET /account/google/login/callback/?code=private&state=private HTTP/1.1", 302),
            None,
        )
        self.assertTrue(RedactOAuthCallback().filter(entry))
        self.assertEqual(entry.getMessage(), '"GET /account/google/login/callback/ HTTP/1.1" 302')
