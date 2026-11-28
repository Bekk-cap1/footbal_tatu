from django.urls import path
from rest_framework.routers import DefaultRouter

from . import statistics, views

router = DefaultRouter()
for prefix, view in [
    ("leagues", views.LeagueViewSet),
    ("seasons", views.SeasonViewSet),
    ("teams", views.TeamViewSet),
    ("players", views.PlayerViewSet),
    ("coaches", views.CoachViewSet),
    ("referees", views.RefereeViewSet),
    ("matches", views.MatchViewSet),
    ("performances", views.PerformanceViewSet),
    ("news", views.NewsViewSet),
    ("health", views.HealthView),
    ("data-sources", views.SourceDatasetViewSet),
]:
    router.register(prefix, view, basename=prefix)
urlpatterns = [
    path(
        "statistics/source-players/",
        statistics.SourcePlayerStatsView.as_view(),
        name="source-player-statistics",
    ),
    path("statistics/standings/", statistics.StandingsView.as_view(), name="standings"),
    path("statistics/players/", statistics.PlayerStatsView.as_view(), name="player-statistics"),
    path("statistics/summary/", statistics.SummaryView.as_view(), name="summary"),
    path("statistics/referees/", statistics.RefereeStatsView.as_view(), name="referee-statistics"),
] + router.urls
