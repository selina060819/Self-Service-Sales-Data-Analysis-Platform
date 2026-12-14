from django.core.cache import cache
from django.http import JsonResponse

from . import chart_service
from sqlalchemy.exc import SQLAlchemyError
from .service1 import send_email_code

from django.conf import settings
from django.http import FileResponse
from django.views.decorators.http import require_GET
from django.views.decorators.http import require_POST
from django.middleware.csrf import get_token, rotate_token
from django.views.decorators.cache import never_cache
from .auth import email_login_required

import joblib
import os
from pathlib import Path
import pandas as pd
from .chart_service import engine
from sqlalchemy import text

import io
from django.http import HttpResponse
from datetime import datetime


@require_GET
def home(request):
    """提供销售分析系统首页。"""
    return FileResponse(
        (settings.BASE_DIR / 'frontend' / 'index.html').open('rb'),
        content_type='text/html; charset=utf-8',
    )


# 统一的返回函数：ensure_ascii=False 让中文正常显示，而不是 \u9a8c\u8bc1 这种乱码
def ok(data, status=200):
    return JsonResponse(data, status=status, json_dumps_params={'ensure_ascii': False})


# ==================== 邮箱验证码登录 ====================

@require_POST
def send_msg(request):
    """发送邮箱验证码。具体逻辑在 service1.py，这里只做转发。"""
    return send_email_code(request)


@require_POST
def login(request):
    """校验验证码并建立邮箱会话，只接受带 CSRF 校验的 POST。"""

    mail = request.POST.get('mail', '').strip()
    vcode = request.POST.get('vcode', '').strip()

    if not mail or not vcode:
        return ok({'code': 400, 'message': '邮箱或验证码缺失'}, status=400)

    saved_code = cache.get(mail)

    if saved_code is None:
        return ok({'code': 400, 'message': '验证码不存在或已过期'}, status=400)

    if vcode != saved_code:
        return ok({'code': 400, 'message': '验证码错误'}, status=400)

    # 验证码是一次性的，用过就删
    cache.delete(mail)

    request.session.cycle_key()
    request.session['verified_email'] = mail
    request.session.set_expiry(86400)  # 登录有效期一天，刷新页面不会退出。
    rotate_token(request)
    response = ok({'code': 200, 'message': '登录成功', 'mail': mail})
    response['Cache-Control'] = 'no-store'
    return response


@never_cache
@require_GET
def session_status(request):
    mail = request.session.get('verified_email')
    return ok({'code': 200, 'authenticated': bool(mail), 'mail': mail,
               'csrfToken': get_token(request)})


@require_POST
def logout(request):
    request.session.flush()
    rotate_token(request)
    return ok({'code': 200, 'message': '已退出登录'})


# ==================== 图表接口 ====================
# 每个函数只做两件事：向 chart_service 要配置、把配置原样返回

def chart_response(builder, cache_key):
    """让前端收到明确提示，不将数据库异常详情暴露到页面。优先读取 Redis 缓存"""
    # 1. 尝试从 Redis 获取缓存
    cached_data = cache.get(cache_key)
    if cached_data:
        return ok(cached_data)

    # 2. 无缓存，查数据库
    try:
        result = builder()
        # 3. 成功查库后，写入 Redis，缓存 300 秒（5分钟）
        cache.set(cache_key, result, 300)
        return ok(result)
    except ValueError as exc:
        return ok({'code': 422, 'message': str(exc)}, status=422)
    except SQLAlchemyError:
        return ok({'code': 503, 'message': '图表查询失败，请检查数据库连接、表名及字段类型'}, status=503)

# ==================== 图表接口 ====================
# 传入专属的 cache_key

@email_login_required
def chart_top_products(request):
    return chart_response(chart_service.top_products, 'chart_top_products')

@email_login_required
def chart_monthly_trend(request):
    return chart_response(chart_service.monthly_trend, 'chart_monthly_trend')

@email_login_required
def chart_category_pie(request):
    return chart_response(chart_service.category_pie, 'chart_category_pie')

@email_login_required
def chart_payment_distribution(request):
    return chart_response(chart_service.payment_distribution, 'chart_payment_distribution')

@email_login_required
def chart_age_average_amount(request):
    return chart_response(chart_service.age_average_amount, 'chart_age_average_amount')


@email_login_required
def chart_kpi(request):
    """获取核心 KPI 数据"""
    from .chart_service import query_rows
    try:
        # 直接写一句 SQL 把 4 个核心指标一次性查出来
        rows = query_rows("""
            SELECT 
                SUM(total_purchase_amount) as total_sales,
                COUNT(*) as total_orders,
                AVG(total_purchase_amount) as avg_amount,
                SUM(returns) / COUNT(*) * 100 as return_rate
            FROM cleaned_ecommerce_data
        """)
        data = rows[0] if rows else {}

        # 处理一下可能为 None 的情况
        return ok({
            'total_sales': round(float(data.get('total_sales') or 0), 2),
            'total_orders': int(data.get('total_orders') or 0),
            'avg_amount': round(float(data.get('avg_amount') or 0), 2),
            'return_rate': round(float(data.get('return_rate') or 0), 2)
        })
    except SQLAlchemyError:
        return ok({'code': 503, 'message': 'KPI 查询失败'}, status=503)

@email_login_required
def chart_gender_pie(request):
    return chart_response(chart_service.gender_pie, 'chart_gender_pie')

@email_login_required
def chart_age_sales(request):
    return chart_response(chart_service.age_sales_bar, 'chart_age_sales')


# 加载机器学习模型
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'churn_model.pkl')
if os.path.exists(MODEL_PATH):
    ml_model = joblib.load(MODEL_PATH)


@email_login_required
def predict_churn_risk(request):
    """预测高危流失客户"""
    if not os.path.exists(MODEL_PATH):
        return ok({'code': 500, 'message': '模型尚未训练'}, status=500)

    try:
        # 找出可能流失的客户进行预测 (这里简化处理，取消费额较高的前100名活跃客户)
        sql = """
            SELECT customer_id, AVG(age) AS avg_age, MAX(gender) AS gender, 
                   SUM(total_purchase_amount) AS total_spent, SUM(returns) AS return_count
            FROM cleaned_ecommerce_data
            WHERE churn = 0 
            GROUP BY customer_id
            ORDER BY total_spent DESC
            LIMIT 100
        """
        with engine.connect() as conn:
            df = pd.read_sql(text(sql), conn)

        df['gender'] = df['gender'].map({'Male': 1, 'Female': 0}).fillna(0)
        X = df[['avg_age', 'gender', 'total_spent', 'return_count']]

        # 预测流失概率
        probs = ml_model.predict_proba(X)[:, 1]  # 获取预测为 1 (流失) 的概率
        df['churn_prob'] = (probs * 100).round(2)

        # 筛选出流失概率 大 的高危客户，按概率排序取前 5 名
        high_risk = df.sort_values('churn_prob', ascending=False).head(5)

        results = high_risk[['customer_id', 'gender', 'total_spent', 'return_count', 'churn_prob']].to_dict('records')

        # 特征重要性
        importances = ml_model.feature_importances_
        feature_names = ['年龄', '性别', '总消费额', '退货次数']
        feature_importance = sorted(zip(feature_names, importances), key=lambda x: x[1], reverse=True)

        return ok({
            'high_risk_customers': results,
            'feature_importance': [{'name': f[0], 'weight': round(float(f[1]) * 100, 2)} for f in feature_importance]
        })

    except Exception as e:
        return ok({'code': 500, 'message': str(e)}, status=500)


@email_login_required
def export_excel_report(request):
    """一键导出多维度经营分析报表"""
    try:
        output = io.BytesIO()

        # 1. 建立数据库连接
        with engine.connect() as conn:
            # Sheet 1: 核心 KPI 概览
            kpi_sql = """
                SELECT SUM(total_purchase_amount) as '总销售额(元)', 
                       COUNT(*) as '总订单量', 
                       ROUND(AVG(total_purchase_amount), 2) as '平均客单价',
                       ROUND(SUM(returns) / COUNT(*) * 100, 2) as '退货率(%)'
                FROM cleaned_ecommerce_data
            """
            df_kpi = pd.read_sql(text(kpi_sql), conn)

            # Sheet 2: 商品品类表现
            cat_sql = """
                SELECT product_category as '商品类别', 
                       COUNT(*) as '订单量', 
                       SUM(total_purchase_amount) as '总销售额'
                FROM cleaned_ecommerce_data
                GROUP BY product_category
                ORDER BY 总销售额 DESC
            """
            df_cat = pd.read_sql(text(cat_sql), conn)

            # Sheet 3: 高价值客户池
            churn_sql = """
                SELECT customer_id as '客户ID', 
                       AVG(age) as '平均年龄', 
                       SUM(total_purchase_amount) as '总消费额',
                       SUM(returns) as '退货次数'
                FROM cleaned_ecommerce_data
                WHERE churn = 0
                GROUP BY customer_id
                ORDER BY 总消费额 DESC
                LIMIT 50
            """
            df_churn = pd.read_sql(text(churn_sql), conn)

        # 2. 将数据写入内存中的 Excel
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df_kpi.to_excel(writer, sheet_name='1.核心KPI', index=False)
            df_cat.to_excel(writer, sheet_name='2.品类表现', index=False)
            df_churn.to_excel(writer, sheet_name='3.高价值客户池', index=False)

        output.seek(0)

        # 3. 返回文件流
        filename = f"Business_Analysis_Report_{datetime.now().strftime('%Y%m%d')}.xlsx"
        response = HttpResponse(
            output.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response

    except Exception as e:
        return ok({'code': 500, 'message': f'报表生成失败：{str(e)}'}, status=500)