from django.contrib.admin.models import LogEntry
from django.contrib.auth import SESSION_KEY, aauthenticate, authenticate, get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse


User = get_user_model()
PASSWORD = "Test-login-438!"


class UserTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("Müller", "Student@EXAMPLE.COM", PASSWORD)

    def test_user_creation_hashes_password(self):
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "Müller")
        self.assertEqual(self.user.email, "Student@example.com")
        self.assertNotEqual(self.user.password, PASSWORD)
        self.assertTrue(self.user.check_password(PASSWORD))
        self.assertTrue(self.user.is_active)
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)

    def test_username_and_email_are_required(self):
        for missing, fields in (
            ("username", {"username": "", "email": "student2@example.com"}),
            ("email", {"username": "Student2", "email": ""}),
        ):
            with self.subTest(missing=missing):
                with self.assertRaises(ValidationError) as caught:
                    User(**fields).full_clean(exclude={"password"})
                self.assertEqual(caught.exception.error_dict[missing][0].code, "blank")
                with self.assertRaises(ValueError):
                    User.objects.create_user(password=PASSWORD, **fields)
                with self.assertRaises(IntegrityError), transaction.atomic():
                    User.objects.bulk_create([User(**fields)])

    def test_username_cannot_use_the_email_identifier_format(self):
        user = User(username="student2@example.com", email="different@example.com")
        with self.assertRaises(ValidationError) as caught:
            user.full_clean(exclude={"password"})
        self.assertIn("username", caught.exception.message_dict)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([user])

    def test_database_rejects_username_duplicates_regardless_of_case(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([
                User(username="MÜLLER", email="different@example.com"),
            ])

    def test_database_rejects_email_duplicates_regardless_of_case(self):
        User.objects.create_user("Student2", "Example@bücher.example", PASSWORD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([
                User(username="Different", email="EXAMPLE@BÜCHER.EXAMPLE"),
            ])

    def test_django_authenticates_by_either_identifier(self):
        for identifier in ("MÜLLER", "STUDENT@EXAMPLE.COM"):
            with self.subTest(identifier=identifier):
                user = authenticate(username=identifier, password=PASSWORD)
                self.assertEqual(user, self.user)
                self.assertIsNone(authenticate(username=identifier, password="invalid"))
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.assertIsNone(authenticate(username=self.user.email, password=PASSWORD))

    async def test_django_async_authentication(self):
        user = await aauthenticate(username="STUDENT@example.com", password=PASSWORD)
        self.assertEqual(user, self.user)

    def test_group_permissions_use_the_custom_model(self):
        group = Group.objects.create(name="User reviewers")
        group.permissions.add(Permission.objects.get(
            content_type__app_label="core", codename="view_user",
        ))
        self.user.groups.add(group)
        user = authenticate(username=self.user.email, password=PASSWORD)
        self.assertTrue(user.has_perm("core.view_user"))
        self.assertFalse(user.has_perm("core.delete_user"))


@override_settings(STORAGES={
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class UserAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        long_domain = ".".join(("a" * 60, "b" * 60, "c" * 25, "example.com"))
        cls.admin = User.objects.create_superuser(
            "Manager", f"staff@{long_domain}", PASSWORD,
        )

    def test_admin_login_by_email_starts_a_session(self):
        url = reverse("admin:login")
        response = self.client.get(url)
        self.assertContains(response, "Username or email")
        self.assertContains(response, 'maxlength="254"')
        response = self.client.post(url, {
            "username": self.admin.email.upper(),
            "password": PASSWORD,
            "next": response.context["next"],
        })
        self.assertRedirects(response, reverse("admin:index"))
        self.assertEqual(self.client.session[SESSION_KEY], str(self.admin.pk))

    def test_admin_add_and_change_forms_support_the_custom_model(self):
        self.client.force_login(self.admin)
        url = reverse("admin:core_user_add")
        fields = {
            "username": "NewStudent",
            "email": "new@example.com",
            "usable_password": "true",
            "_save": "Save",
        }
        response = self.client.post(url, {
            **fields, "password1": "password", "password2": "password",
        })
        errors = response.context["adminform"].form.errors.as_data()
        password_errors = [error.code for error in errors["password2"]]
        self.assertIn("password_too_common", password_errors)

        response = self.client.post(url, {
            **fields, "password1": PASSWORD, "password2": PASSWORD,
        })
        user = User.objects.get(username="NewStudent")
        change_url = reverse("admin:core_user_change", args=[user.pk])
        self.assertRedirects(response, change_url)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertTrue(
            LogEntry.objects.filter(user=self.admin, object_id=str(user.pk)).exists()
        )

        response = self.client.get(change_url)
        self.assertEqual(response.status_code, 200)
        form_fields = response.context["adminform"].form.fields
        self.assertIn("email", form_fields)
        self.assertIn("groups", form_fields)
        self.assertIn("user_permissions", form_fields)
        self.assertNotIn("first_name", form_fields)
        self.assertNotIn("last_name", form_fields)
