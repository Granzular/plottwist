from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.core.exceptions import ValidationError

from .account_codes import allow_password_login
from .models import User


class UserAdminCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("username", "email")


class UserAdminChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User


class UserAdminAuthenticationForm(AdminAuthenticationForm):
    username = forms.CharField(
        label="Username or email",
        max_length=User._meta.get_field(User.EMAIL_FIELD).max_length,
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Django's form sets the limit from USERNAME_FIELD. An email can be longer.
        identifier = self.fields["username"]
        identifier.max_length = self.base_fields["username"].max_length
        identifier.widget.attrs["maxlength"] = identifier.max_length

    def clean(self):
        identifier = self.cleaned_data.get("username")
        if self.request is not None and identifier and not allow_password_login(self.request, identifier):
            raise ValidationError("Sign-in is temporarily unavailable. Try again shortly.")
        return super().clean()


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    add_form = UserAdminCreationForm
    form = UserAdminChangeForm
    fieldsets = (
        (None, {"fields": ("username", "email", "password")}),
        *DjangoUserAdmin.fieldsets[2:],
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "username", "email", "usable_password", "password1", "password2",
                ),
            },
        ),
    )
    list_display = ("username", "email", "is_staff")
    search_fields = ("username", "email")


admin.site.login_form = UserAdminAuthenticationForm
