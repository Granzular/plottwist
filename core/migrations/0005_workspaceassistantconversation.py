# Generated for multi-message, workspace-scoped assistant conversations.
from django.db import migrations, models
import django.db.models.deletion


def migrate_existing_state(apps, schema_editor):
    State = apps.get_model("core", "WorkspaceAssistantState")
    Conversation = apps.get_model("core", "WorkspaceAssistantConversation")
    Message = apps.get_model("core", "WorkspaceAssistantMessage")
    for state in State.objects.select_related("workspace").iterator():
        conversation = Conversation.objects.create(workspace_id=state.workspace_id)
        if state.question:
            user_message = Message.objects.create(
                conversation=conversation, role="user", content=state.question
            )
        if state.solution:
            solution = state.solution
            explanation = solution.get("explanation", "")
            Message.objects.create(
                conversation=conversation,
                role="assistant",
                content=explanation or "Generated MATLAB solution",
                metadata={"solution": solution},
            )


class Migration(migrations.Migration):
    dependencies = [("core", "0004_workspaceassistantstate")]

    operations = [
        migrations.CreateModel(
            name="WorkspaceAssistantConversation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("workspace", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="assistant_conversation", to="core.workspace")),
            ],
        ),
        migrations.CreateModel(
            name="WorkspaceAssistantMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("user", "User"), ("assistant", "Assistant")], max_length=10)),
                ("content", models.TextField()),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="core.workspaceassistantconversation")),
                ("reply_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="regenerations", to="core.workspaceassistantmessage")),
            ],
            options={"ordering": ("created_at", "pk")},
        ),
        migrations.RunPython(migrate_existing_state, migrations.RunPython.noop),
        migrations.DeleteModel(name="WorkspaceAssistantState"),
    ]
