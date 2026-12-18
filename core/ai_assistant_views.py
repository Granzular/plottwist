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
