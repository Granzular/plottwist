import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from .db import IdentityLower


class UserManager(DjangoUserManager):
    def _create_user_object(self, username, email, password, **extra_fields):
        if not email or not email.strip():
            raise ValueError("The given email must be set")
        return super()._create_user_object(username, email, password, **extra_fields)

    def _matching_identifier(self, identifier):
        # Usernames cannot contain '@', so a login always addresses one field.
        field = "email" if "@" in identifier else "username"
        return self.alias(identifier_lower=IdentityLower(field)).filter(
            identifier_lower=IdentityLower(models.Value(identifier))
        )

    def get_by_natural_key(self, username):
        return self._matching_identifier(username).get()

    async def aget_by_natural_key(self, username):
        return await self._matching_identifier(username).aget()


class User(AbstractUser):
    first_name = None
    last_name = None

    username_validator = RegexValidator(
        regex=r"^[\w.+-]+\Z",
        message=_("Enter a username using only letters, numbers, and ./+/-/_."),
    )
    username = models.CharField(
        _("username"),
        max_length=150,
        unique=True,
        help_text=_(
            "Required. 150 characters or fewer. Letters, digits and ./+/-/_ only."
        ),
        validators=[username_validator],
    )
    email = models.EmailField(_("email address"))

    objects = UserManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            models.UniqueConstraint(
                IdentityLower("username"),
                name="core_user_username_ci_unique",
                violation_error_message=_("A user with that username already exists."),
            ),
            models.UniqueConstraint(
                IdentityLower("email"),
                name="core_user_email_ci_unique",
                violation_error_message=_(
                    "A user with that email address already exists."
                ),
            ),
            models.CheckConstraint(
                condition=~models.Q(username="") & ~models.Q(username__contains="@"),
                name="core_user_username_valid_identifier",
            ),
            models.CheckConstraint(
                condition=models.Q(email__contains="@"),
                name="core_user_email_valid_identifier",
            ),
        ]

    def get_full_name(self):
        return self.get_username()

    def get_short_name(self):
        return self.get_username()


class AccountCode(models.Model):
    class Purpose(models.TextChoices):
        SIGNUP = "signup", "Verify your email"
        RESET = "reset", "Reset your password"
        EMAIL = "email", "Verify your new email"
        DELETE = "delete", "Confirm account deletion"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purpose = models.CharField(max_length=8, choices=Purpose)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, related_name="+"
    )
    email = models.EmailField()
    payload = models.JSONField(default=dict)
    digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True)
    attempts = models.PositiveSmallIntegerField(default=0)


class AccountThrottle(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    expires_at = models.DateTimeField(db_index=True)
    count = models.PositiveIntegerField(default=0)


class Workspace(models.Model):
    """A user's explicitly saved Plottwist workspace."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="workspaces"
    )
    name = models.CharField(max_length=100)
    matlab_code = models.TextField()
    python_code = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("user", "name"), name="core_workspace_user_name_unique"
            ),
        ]

    def __str__(self):
        return self.name


class WorkspaceAssistantConversation(models.Model):
    """The single assistant conversation belonging to a saved workspace."""

    workspace = models.OneToOneField(
        Workspace, on_delete=models.CASCADE, related_name="assistant_conversation"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"AI assistant conversation: {self.workspace}"


class WorkspaceAssistantMessage(models.Model):
    """An ordered user or assistant message in a workspace conversation."""

    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(
        WorkspaceAssistantConversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)
    reply_to = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="regenerations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")

    def __str__(self):
        return f"{self.role}: {self.content[:60]}"


class WorkspaceFigure(models.Model):
    """PNG output stored in the database with its saved workspace."""

    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="figures"
    )
    position = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=255)
    image = models.BinaryField()

    class Meta:
        ordering = ("position",)
        constraints = [
            models.UniqueConstraint(
                fields=("workspace", "position"),
                name="core_workspace_figure_position_unique",
            ),
        ]
