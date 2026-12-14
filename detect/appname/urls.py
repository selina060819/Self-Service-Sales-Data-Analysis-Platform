from django.urls import path

from . import views

# 有多少个视图，就配多少个路由
urlpatterns = [
    # 邮箱验证码
    path('send_vcode/', views.send_msg, name='send'),
    path('login/', views.login, name='login'),
    path('session/', views.session_status, name='session-status'),
    path('logout/', views.logout, name='logout'),

    # 图表接口
    path('chart/top-products/', views.chart_top_products, name='top-products'),
    path('chart/monthly-trend/', views.chart_monthly_trend, name='monthly-trend'),
    path('chart/category-pie/', views.chart_category_pie, name='category-pie'),
    path("chart/payment-distribution/",views.chart_payment_distribution,name="payment-distribution",),
    path("chart/age-average-amount/",views.chart_age_average_amount,name="age-average-amount",),
    path('chart/kpi/', views.chart_kpi, name='kpi'),
    path('chart/gender-pie/', views.chart_gender_pie, name='gender-pie'),
    path('chart/age-sales/', views.chart_age_sales, name='age-sales'),
    path('chart/ml-predict/', views.predict_churn_risk, name='ml-predict'),
    path('chart/export-excel/', views.export_excel_report, name='export-excel'),
]
