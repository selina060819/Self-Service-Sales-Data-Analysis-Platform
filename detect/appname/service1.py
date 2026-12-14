import random
import smtplib
from email.mime.text import MIMEText  # 文本协议

from django.core.cache import cache
from django.http import JsonResponse

try:
    from .local_config import MAIL_FROM, MAIL_AUTH_CODE
except ImportError:
    # 没有 local_config.py 时不会崩，只会返回"未配置"的提示
    MAIL_FROM = ''
    MAIL_AUTH_CODE = ''


def _json(data, status=200):
    """统一返回 JSON，ensure_ascii=False 保证中文正常显示。"""
    return JsonResponse(data, status=status, json_dumps_params={'ensure_ascii': False})


def send_email_code(request):
    """生成 4 位验证码，发到用户邮箱，并缓存 5 分钟。"""

    # 兼容 GET 和 POST：前端用哪种方式传参数都能取到
    to_mail = (request.POST.get('to_mail') or request.GET.get('to_mail') or '').strip()

    # 1. 参数校验（缺参数直接返回，不要让它走到发邮件那一步）
    if not to_mail:
        return _json({'code': 400, 'message': '缺少 to_mail 参数'}, 400)
    if not MAIL_FROM or not MAIL_AUTH_CODE:
        return _json({'code': 500, 'message': '未配置发件邮箱，请检查 local_config.py'}, 500)

    # 2. 生成验证码
    code = str(random.randint(1000, 9999))

    # 3. 组装邮件（charset 必须给 utf-8，否则中文会乱码）
    msg = MIMEText(f'您的登录验证码：{code}，有效期：5 分钟', 'plain', 'utf-8')
    msg['From'] = MAIL_FROM
    msg['To'] = to_mail
    msg['Subject'] = '登录验证码'

    # 4. 发送：发邮件任何一步都可能失败（授权码错、网络断、被限流），必须兜住
    try:
        smtp = smtplib.SMTP_SSL('smtp.qq.com', 465, timeout=10)
        smtp.login(MAIL_FROM, MAIL_AUTH_CODE)
        smtp.sendmail(MAIL_FROM, [to_mail], msg.as_string())
        smtp.quit()
    except Exception as e:
        print('发邮件失败:', repr(e))
        return _json({'code': 500, 'message': f'邮件发送失败：{e}'}, 500)

    # 5. 发送成功后才写缓存，key 用邮箱，300 秒过期
    cache.set(to_mail, code, 300)
    return _json({'code': 200, 'message': '验证码已发送'})
