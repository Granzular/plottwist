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
    return JsonResponse({"id": workspace.pk, "name": workspace.name}, status=201)


@login_required
@require_GET
def workspace_detail(request, workspace_id):
    try:
        workspace = Workspace.objects.get(pk=workspace_id, user=request.user)
    except (Workspace.DoesNotExist, ValueError):
        raise Http404("Workspace not found.")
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
    return JsonResponse({"deleted": True})



_ASSISTANT_MAX_QUESTION_CHARS = 8000
_ASSISTANT_MAX_CODE_CHARS = 24000
_ASSISTANT_MAX_EXPLANATION_CHARS = 5000
_ASSISTANT_MAX_NOTES = 8
_ASSISTANT_MAX_NOTE_CHARS = 500


def _valid_assistant_state(payload):
    if not isinstance(payload, dict) or set(payload) != {"question", "solution"}:
        return False
    question = payload["question"]
    solution = payload["solution"]
    if not isinstance(question, str) or len(question) > _ASSISTANT_MAX_QUESTION_CHARS:
        return False
    if solution is None:
        return True
    if not isinstance(solution, dict) or set(solution) != {"matlab_code", "explanation", "notes"}:
        return False
    code = solution["matlab_code"]
    explanation = solution["explanation"]
    notes = solution["notes"]
    return (
        isinstance(code, str) and len(code) <= _ASSISTANT_MAX_CODE_CHARS
        and isinstance(explanation, str) and len(explanation) <= _ASSISTANT_MAX_EXPLANATION_CHARS
        and isinstance(notes, list) and len(notes) <= _ASSISTANT_MAX_NOTES
        and all(isinstance(note, str) and len(note) <= _ASSISTANT_MAX_NOTE_CHARS for note in notes)
    )


@login_required
@require_http_methods(["GET", "POST"])
def workspace_assistant_state(request, workspace_id):
    if request.method == "POST":
        return workspace_assistant_state_save(request, workspace_id)
    from .models import WorkspaceAssistantState

    try:
        workspace = Workspace.objects.get(pk=workspace_id, user=request.user)
    except (Workspace.DoesNotExist, ValueError):
        raise Http404("Workspace not found.")
    state = WorkspaceAssistantState.objects.filter(workspace=workspace).first()
    response = JsonResponse({
        "exists": state is not None,
        "question": state.question if state else "",
        "solution": state.solution if state else None,
    })
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@login_required
@require_POST
def workspace_assistant_state_save(request, workspace_id):
    from .models import WorkspaceAssistantState

    payload = _payload(request)
    if payload is None or not _valid_assistant_state(payload):
        return JsonResponse({"error": "Invalid assistant state."}, status=400)
    try:
        workspace = Workspace.objects.get(pk=workspace_id, user=request.user)
    except (Workspace.DoesNotExist, ValueError):
        raise Http404("Workspace not found.")
    state, _ = WorkspaceAssistantState.objects.update_or_create(
        workspace=workspace,
        defaults={"question": payload["question"], "solution": payload["solution"]},
    )
    response = JsonResponse({
        "saved": True,
        "question": state.question,
        "solution": state.solution,
        "updated_at": state.updated_at.isoformat(),
    })
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
