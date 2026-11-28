from rest_framework.routers import DefaultRouter

from . import views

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
]:
    router.register(prefix, view, basename=prefix)
urlpatterns = router.urls
