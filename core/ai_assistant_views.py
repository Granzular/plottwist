import json

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required

from .ai_assistant import MAX_QUESTION_CHARS, generate_dsp_solution


@never_cache
@login_required
@require_POST
def generate(request):
    if request.content_type != "application/json":
        return JsonResponse({"error": "Submit the DSP question as JSON."}, status=415)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "The request could not be read."}, status=400)
    if not isinstance(payload, dict) or set(payload) - {"question", "history"} or "question" not in payload:
        return JsonResponse({"error": "Submit a valid DSP question."}, status=400)
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        return JsonResponse({"error": "Enter a DSP question."}, status=400)
    if len(question) > MAX_QUESTION_CHARS:
        return JsonResponse({"error": "The question is too long. Keep it under 8,000 characters."}, status=413)

    history = payload.get("history", [])
    if (not isinstance(history, list) or len(history) > 12
            or any(not isinstance(item, dict) or set(item) != {"role", "content"}
                   or not isinstance(item["role"], str) or item["role"] not in {"user", "assistant"}
                   or not isinstance(item["content"], str)
                   or len(item["content"]) > (MAX_QUESTION_CHARS if item["role"] == "user" else 29032)
                   for item in history)
            or sum(len(item["content"]) for item in history) > 48000):
        return JsonResponse({"error": "The conversation context is invalid or too large."}, status=400)

    result = generate_dsp_solution(question, history)
    if not result["success"]:
        return JsonResponse({"error": result["error"]}, status=502)
    response = JsonResponse({key: value for key, value in result.items() if key != "success"})
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


def _assistant_message_json(message):
    return {
        "id": message.pk,
        "role": message.role,
        "content": message.content,
        "metadata": message.metadata,
        "reply_to": message.reply_to_id,
        "created_at": message.created_at.isoformat(),
    }


@never_cache
@login_required
@require_POST
def workspace_turn(request, workspace_id):
    """Persist and generate one assistant turn for an owned, active workspace."""
    from .models import (
        Workspace,
        WorkspaceAssistantConversation,
        WorkspaceAssistantMessage,
    )

    if request.content_type != "application/json":
        return JsonResponse({"error": "Submit the DSP question as JSON."}, status=415)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "The request could not be read."}, status=400)
    if not isinstance(payload, dict) or set(payload) != {"question"}:
        return JsonResponse({"error": "Submit a valid DSP question."}, status=400)
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        return JsonResponse({"error": "Enter a DSP question."}, status=400)
    question = question.strip()
    if len(question) > MAX_QUESTION_CHARS:
        return JsonResponse(
            {"error": "The question is too long. Keep it under 8,000 characters."},
            status=413,
        )

    try:
        workspace = Workspace.objects.get(pk=workspace_id, user=request.user)
    except (Workspace.DoesNotExist, ValueError):
        from django.http import Http404
        raise Http404("Workspace not found.")

    if request.session.get("active_workspace_id") != workspace.pk:
        return JsonResponse(
            {"error": "Load this workspace before interacting with its assistant."},
            status=409,
        )

    conversation, _ = WorkspaceAssistantConversation.objects.get_or_create(
        workspace=workspace
    )
    user_message = WorkspaceAssistantMessage.objects.create(
        conversation=conversation,
        role=WorkspaceAssistantMessage.Role.USER,
        content=question,
        metadata={},
    )
    conversation.save(update_fields=("updated_at",))

    history = []
    context_size = 0
    previous_messages = list(
        conversation.messages.exclude(pk=user_message.pk)
        .order_by("-created_at", "-pk")[:6]
    )
    for message in reversed(previous_messages):
        content = message.content
        if message.role == WorkspaceAssistantMessage.Role.ASSISTANT:
            response_data = message.metadata.get("response") or message.metadata.get("solution")
            if isinstance(response_data, dict) and response_data.get("matlab_code"):
                content += "\\nMATLAB code:\\n" + response_data["matlab_code"]
        if context_size + len(content) > 48000:
            continue
        history.append({"role": message.role, "content": content})
        context_size += len(content)

    result = generate_dsp_solution(question, history)
    user_json = _assistant_message_json(user_message)
    if not result["success"]:
        response = JsonResponse(
            {"error": result["error"], "user_message": user_json},
            status=502,
        )
    else:
        solution = {
            "matlab_code": result.get("matlab_code") or "",
            "explanation": result["explanation"],
            "notes": result.get("notes") or [],
        }
        metadata = {"response": solution}
        if solution["matlab_code"]:
            metadata["solution"] = solution
        assistant_message = WorkspaceAssistantMessage.objects.create(
            conversation=conversation,
            role=WorkspaceAssistantMessage.Role.ASSISTANT,
            content=solution["explanation"],
            metadata=metadata,
        )
        conversation.save(update_fields=("updated_at",))
        response = JsonResponse({
            "user_message": user_json,
            "assistant_message": _assistant_message_json(assistant_message),
        }, status=201)

    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
