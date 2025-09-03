from django.contrib import admin
from django.urls import path, include
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
from Nyxia import routing as NyxiaPrivateChat

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('Nyxia.urls')),
]

application = ProtocolTypeRouter({
    'websocket': AuthMiddlewareStack(
        URLRouter(
            NyxiaPrivateChat.websocket_urlpatterns
        )
    ),
})