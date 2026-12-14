from django.urls import path
from . import views

urlpatterns = [
    path("csrf/", views.csrf_token, name="csrf"),
    path("chat/", views.ai_chat, name="ai_chat"),
]