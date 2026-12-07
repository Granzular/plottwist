from django import forms
from django.contrib.auth.forms import AuthenticationForm, SetPasswordMixin
from django.contrib.auth.password_validation import validate_password

from .models import User


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Email or username", max_length=254,
        widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none"}),
    )
    error_messages = {
        "invalid_login": "The email or username and password didn’t match.",
        "inactive": "The email or username and password didn’t match.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].max_length = 254
        self.fields["username"].widget.attrs["maxlength"] = 254


class EmailForm(forms.Form):
    email = forms.EmailField(
        label="Email address", max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )


class UsernameForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none"}),
    )

    def clean_username(self):
        username = User.normalize_username(self.cleaned_data["username"])
        return User._meta.get_field("username").clean(username, None)


class RegistrationForm(SetPasswordMixin, UsernameForm, EmailForm):
    field_order = ("email", "username", "password1", "password2")
    password1, password2 = SetPasswordMixin.create_password_fields()

    def clean(self):
        super().clean()
        self.validate_passwords()
        if password := self.cleaned_data.get("password1"):
            candidate = User(
                username=self.cleaned_data.get("username", ""),
                email=self.cleaned_data.get("email", ""),
            )
            try:
                validate_password(password, candidate)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return self.cleaned_data


class CodeForm(forms.Form):
    code = forms.RegexField(
        r"^[0-9]{6}\Z", label="Verification code", min_length=6, max_length=6,
        error_messages={"invalid": "Enter the six-digit code from the email."},
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code"}),
    )


class ResetCodeForm(SetPasswordMixin, CodeForm):
    password1, password2 = SetPasswordMixin.create_password_fields(
        label1="New password", label2="Confirm new password",
    )

    def clean(self):
        super().clean()
        self.validate_passwords()
        return self.cleaned_data


class DeleteForm(forms.Form):
    confirm = forms.BooleanField(label="I understand my account will be permanently deleted.")
