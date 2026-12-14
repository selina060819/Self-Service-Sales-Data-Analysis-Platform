"""邮箱会话验证：页面隐藏之外，接口也必须验证身份。"""
from functools import wraps
from django.http import JsonResponse


def email_login_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.session.get('verified_email'):
            return JsonResponse({'code': 401, 'message': '请先登录'}, status=401)
        response = view(request, *args, **kwargs)
        response['Cache-Control'] = 'no-store'
        return response
    return wrapped
