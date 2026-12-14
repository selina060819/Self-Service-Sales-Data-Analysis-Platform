from django.shortcuts import render

# Create your views here.

import json
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.http import require_GET, require_POST
from .chat import chat


@require_GET
def csrf_token(request):
    """给前端提供 CSRF Token。"""
    response = JsonResponse({"csrfToken": get_token(request)})
    response["Cache-Control"] = "no-store"
    return response


@require_POST
def ai_chat(request):
    try:
        body = json.loads(request.body)
    except Exception:
        return JsonResponse({"code": 400, "message": "请求体不是合法 JSON"})

    question = (body.get("question") or "").strip()
    if not question:
        return JsonResponse({"code": 400, "message": "question 不能为空"})

    try:
        answer = chat(question)
    except Exception as e:
        return JsonResponse({"code": 500, "message": f"服务异常：{e}"})

     return JsonResponse({"code": 200, "answer": answer})