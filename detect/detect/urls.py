"""
URL configuration for detect project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path

from appname.views import home


urlpatterns = [
    # 项目首页
    path("", home, name="home"),

    # Django 管理后台
    path("admin/", admin.site.urls),

    # 新的独立 AI 应用
    path("api/ai/", include("AI_assistant.urls")),

    # 原来的邮箱和图表应用
    path("api/", include("appname.urls")),
]
