"""Authenticated persistence endpoints for explicitly saved workspaces."""

import json
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from . import artifacts
from . import workflow
from .models import Workspace, WorkspaceFigure


def _payload(request):
    if int(request.META.get("CONTENT_LENGTH") or 0) > workflow.MAX_SOURCE_BYTES + 4096:
        return None
    if request.content_type != "application/json":
        return None
    try:
        value = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


@login_required
@require_GET
def workspace_list(request):
    items = Workspace.objects.filter(user=request.user).values(
        "id", "name", "created_at", "updated_at"
    )
    response = JsonResponse({"workspaces": list(items)})
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
def workspace_save(request):
    payload = _payload(request)
    if payload is None:
        return JsonResponse({"error": "Invalid request."}, status=400)

    name = payload.get("name")
    execution_id = payload.get("execution_id")
    source = payload.get("matlab_code")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        return JsonResponse({"error": "Enter a workspace name (up to 100 characters)."}, status=400)
    if not isinstance(source, str):
        return JsonResponse({"error": "MATLAB source is required."}, status=400)
    if len(source.encode("utf-8")) > workflow.MAX_SOURCE_BYTES:
        return JsonResponse({"error": "MATLAB source exceeds the size limit."}, status=413)
    workspace_id = payload.get("workspace_id")
    existing = None
    if workspace_id is not None:
        try:
            existing = Workspace.objects.get(pk=workspace_id, user=request.user)
        except (Workspace.DoesNotExist, ValueError, TypeError):
            raise Http404("Workspace not found.")

    # Renaming an unchanged restored snapshot does not need a fresh execution.
    if not execution_id and existing and existing.matlab_code == source:
        try:
            existing.name = name.strip()
            existing.save(update_fields=("name", "updated_at"))
        except IntegrityError:
            return JsonResponse(
                {"error": "You already have a workspace with that name."}, status=409
            )
        request.session["active_workspace_id"] = existing.pk
        return JsonResponse({"id": existing.pk, "name": existing.name}, status=200)

    if not execution_id:
        return JsonResponse({"error": "Run the current source before saving it."}, status=400)

    try:
        result = artifacts.load_result(execution_id, request.session.get("plottwist_owner"))
    except (OSError, ValueError):
        return JsonResponse(
            {"error": "The run result has expired. Run the source again before saving."},
            status=409,
        )
    if result.get("matlab_code") != source:
        return JsonResponse(
            {"error": "The source has changed since the last run. Run it again before saving."},
            status=409,
        )

    try:
        with transaction.atomic():
            if existing:
                workspace = existing
                workspace.name = name.strip()
                workspace.matlab_code = source
                workspace.python_code = result.get("python_code") or ""
                workspace.save(update_fields=("name", "matlab_code", "python_code", "updated_at"))
                workspace.figures.all().delete()
            else:
                workspace = Workspace.objects.create(
                    user=request.user,
                    name=name.strip(),
                    matlab_code=source,
                    python_code=result.get("python_code") or "",
                )

            figures = [
                artifacts.read_figure(result, index)
                for index in range(len(result.get("figures", [])))
            ]
            WorkspaceFigure.objects.bulk_create([
                WorkspaceFigure(
                    workspace=workspace,
                    position=index,
                    name=figure.get("name") or f"figure-{index + 1:03d}.png",
                    image=figure["data"],
                )
                for index, figure in enumerate(figures)
            ])
    except IntegrityError:
        return JsonResponse(
            {"error": "You already have a workspace with that name."}, status=409
        )
    request.session["active_workspace_id"] = workspace.pk
    return JsonResponse({"id": workspace.pk, "name": workspace.name}, status=201)


@login_required
@require_GET
def workspace_detail(request, workspace_id):
    try:
        workspace = Workspace.objects.get(pk=workspace_id, user=request.user)
    except (Workspace.DoesNotExist, ValueError):
        raise Http404("Workspace not found.")
    request.session["active_workspace_id"] = workspace.pk
    figures = [
        {
            "position": figure.position,
            "name": figure.name,
            "url": reverse("core:workspace_figure", args=(workspace.pk, figure.position)),
        }
        for figure in workspace.figures.all()
    ]
    response = JsonResponse({
        "id": workspace.pk,
        "name": workspace.name,
        "matlab_code": workspace.matlab_code,
        "python_code": workspace.python_code,
        "figures": figures,
    })
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_GET
def workspace_figure(request, workspace_id, position):
    try:
        figure = WorkspaceFigure.objects.get(
            workspace_id=workspace_id, workspace__user=request.user, position=position
        )
    except (WorkspaceFigure.DoesNotExist, ValueError):
        raise Http404("Figure not found.")
    response = FileResponse(
        BytesIO(bytes(figure.image)),
        as_attachment=request.GET.get("download") == "1",
        filename=figure.name,
        content_type="image/png",
    )
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
def workspace_delete(request, workspace_id):
    try:
        workspace = Workspace.objects.get(pk=workspace_id, user=request.user)
    except (Workspace.DoesNotExist, ValueError):
        raise Http404("Workspace not found.")
    workspace.delete()
    if request.session.get("active_workspace_id") == workspace_id:
        request.session.pop("active_workspace_id", None)
    return JsonResponse({"deleted": True})



_ASSISTANT_MAX_QUESTION_CHARS = 8000
_ASSISTANT_MAX_CODE_CHARS = 24000
_ASSISTANT_MAX_EXPLANATION_CHARS = 5000
_ASSISTANT_MAX_NOTES = 8
_ASSISTANT_MAX_NOTE_CHARS = 500
_ASSISTANT_MAX_MESSAGE_CHARS = 32000


def _valid_assistant_message(payload):
    if not isinstance(payload, dict) or set(payload) - {"role", "content", "metadata", "reply_to"}:
        return False
    if not {"role", "content"}.issubset(payload):
        return False
    role, content = payload["role"], payload["content"]
    metadata = payload.get("metadata", {})
    if role not in ("user", "assistant") or not isinstance(content, str):
        return False
    if not content.strip() or len(content) > _ASSISTANT_MAX_MESSAGE_CHARS or not isinstance(metadata, dict):
        return False
    if role == "user" and (metadata or len(content) > _ASSISTANT_MAX_QUESTION_CHARS):
        return False
    if role == "assistant":
        if set(metadata) - {"response", "solution"}:
            return False
        # "response" stores every assistant answer, including conceptual-only
        # replies. "solution" remains the executable-code convenience field
        # used by older messages and editor-transfer actions.
        for key in ("response", "solution"):
            if key not in metadata:
                continue
            response = metadata[key]
            if not isinstance(response, dict) or set(response) != {"matlab_code", "explanation", "notes"}:
                return False
            if not isinstance(response["matlab_code"], str) or len(response["matlab_code"]) > _ASSISTANT_MAX_CODE_CHARS:
                return False
            if not isinstance(response["explanation"], str) or len(response["explanation"]) > _ASSISTANT_MAX_EXPLANATION_CHARS:
                return False
            notes = response["notes"]
            if not isinstance(notes, list) or len(notes) > _ASSISTANT_MAX_NOTES:
                return False
            if not all(isinstance(note, str) and len(note) <= _ASSISTANT_MAX_NOTE_CHARS for note in notes):
                return False
    reply_to = payload.get("reply_to")
    return reply_to is None or (isinstance(reply_to, int) and not isinstance(reply_to, bool))


def _message_json(message):
    return {
        "id": message.pk, "role": message.role, "content": message.content,
        "metadata": message.metadata, "reply_to": message.reply_to_id,
        "created_at": message.created_at.isoformat(),
    }


@login_required
@require_http_methods(["GET", "POST"])
def workspace_assistant_conversation(request, workspace_id):
    from .models import WorkspaceAssistantConversation, WorkspaceAssistantMessage

    try:
        workspace = Workspace.objects.get(pk=workspace_id, user=request.user)
    except (Workspace.DoesNotExist, ValueError):
        raise Http404("Workspace not found.")
    conversation, _ = WorkspaceAssistantConversation.objects.get_or_create(workspace=workspace)
    if request.method == "GET":
        response = JsonResponse({
            "conversation_id": conversation.pk, "workspace_id": workspace.pk,
            "messages": [_message_json(message) for message in conversation.messages.all()],
        })
    else:
        if request.session.get("active_workspace_id") != workspace.pk:
            return JsonResponse({"error": "Load this workspace before interacting with its assistant."}, status=409)
        payload = _payload(request)
        if payload is None or not _valid_assistant_message(payload):
            return JsonResponse({"error": "Invalid assistant message."}, status=400)
        reply_to = None
        if payload.get("reply_to") is not None:
            try:
                reply_to = WorkspaceAssistantMessage.objects.get(
                    pk=payload["reply_to"], conversation=conversation, role="assistant"
                )
            except (WorkspaceAssistantMessage.DoesNotExist, ValueError, TypeError):
                return JsonResponse({"error": "Referenced assistant response was not found."}, status=400)
        message = WorkspaceAssistantMessage.objects.create(
            conversation=conversation, role=payload["role"], content=payload["content"],
            metadata=payload.get("metadata", {}), reply_to=reply_to,
        )
        conversation.save(update_fields=("updated_at",))
        response = JsonResponse({"saved": True, "message": _message_json(message)}, status=201)
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@login_required
@require_GET
def assistant_conversation_history(request):
    from .models import WorkspaceAssistantConversation

    conversations = WorkspaceAssistantConversation.objects.filter(
        workspace__user=request.user, messages__isnull=False
    ).distinct().select_related("workspace").prefetch_related("messages").order_by("-updated_at", "-pk")
    items = []
    for conversation in conversations:
        latest = conversation.messages.order_by("-created_at", "-pk").first()
        items.append({
            "id": conversation.pk, "workspace_id": conversation.workspace_id,
            "workspace_name": conversation.workspace.name,
            "updated_at": conversation.updated_at.isoformat(),
            "message_count": conversation.messages.count(),
            "preview": latest.content[:180] if latest else "No messages yet",
        })
    response = JsonResponse({"conversations": items})
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@login_required
@require_GET
def assistant_conversation_detail(request, conversation_id):
    from .models import WorkspaceAssistantConversation

    try:
        conversation = WorkspaceAssistantConversation.objects.select_related("workspace").prefetch_related(
            "messages"
        ).get(pk=conversation_id, workspace__user=request.user)
    except (WorkspaceAssistantConversation.DoesNotExist, ValueError):
        raise Http404("Conversation not found.")
    response = JsonResponse({
        "id": conversation.pk, "workspace_id": conversation.workspace_id,
        "workspace_name": conversation.workspace.name,
        "messages": [_message_json(message) for message in conversation.messages.all()],
        "read_only": True,
    })
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
