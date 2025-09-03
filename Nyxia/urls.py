from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

urlpatterns = [
    # Authentication endpoints
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    
    # API endpoints
    path('users/', views.UserView.as_view(), name='user-list'),
    path('chats/', views.DirectChatView.as_view(), name='chat-list'),
    path('group-chats/', views.GroupChatView.as_view(), name='group-chat-list'),
    path('chats/<uuid:chat_id>/messages/', views.MessageView.as_view(), name='chat-messages'),
]