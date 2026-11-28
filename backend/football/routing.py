from django.urls import path

from .consumers import SeasonMatchesConsumer

websocket_urlpatterns = [
    path("ws/seasons/<uuid:season_id>/matches/", SeasonMatchesConsumer.as_asgi()),
]
