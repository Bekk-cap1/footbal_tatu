from collections.abc import Mapping
from contextlib import contextmanager

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from . import models
from . import serializers as api
from .filters import MatchFilter


@contextmanager
def validated_write():
    try:
        with transaction.atomic():
            yield
    except IntegrityError as exc:
        raise ValidationError(
            "Write conflicts with an existing record or database constraint."
        ) from exc


class SafeViewSet(viewsets.ModelViewSet):
    """Serialize writes to prevent concurrent edits bypassing cross-record validation."""

    def create(self, request, *args, **kwargs):
        with validated_write():
            self.lock_domain()
            return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        with validated_write():
            self.lock_domain()
            return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        with validated_write():
            self.lock_domain()
            try:
                return super().destroy(request, *args, **kwargs)
            except ProtectedError as exc:
                raise ValidationError("This record is referenced by other records.") from exc

    def lock_domain(self):
        if self.action in ["update", "partial_update", "destroy"]:
            obj = self.get_object()
            get_object_or_404(self.queryset.model.objects.select_for_update(), pk=obj.pk)


class LeagueViewSet(SafeViewSet):
    queryset = models.League.objects.all()
    serializer_class = api.LeagueSerializer
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]


class SeasonViewSet(SafeViewSet):
    queryset = models.Season.objects.select_related("league")
    serializer_class = api.SeasonSerializer
    filterset_fields = ["league"]
    ordering_fields = ["starts_on", "name"]


class TeamViewSet(SafeViewSet):
    queryset = models.Team.objects.all()
    serializer_class = api.TeamSerializer
    search_fields = ["name", "city"]
    ordering_fields = ["name", "created_at"]


class PlayerViewSet(SafeViewSet):
    queryset = models.Player.objects.select_related("team")
    serializer_class = api.PlayerSerializer
    filterset_fields = ["team", "position"]
    search_fields = ["name"]
    ordering_fields = ["name", "number"]


class CoachViewSet(SafeViewSet):
    queryset = models.Coach.objects.select_related("team")
    serializer_class = api.CoachSerializer
    filterset_fields = ["team"]
    search_fields = ["name"]
    ordering_fields = ["name"]


class RefereeViewSet(SafeViewSet):
    queryset = models.Referee.objects.all()
    serializer_class = api.RefereeSerializer
    search_fields = ["name"]
    ordering_fields = ["name"]


class MatchViewSet(SafeViewSet):
    queryset = models.Match.objects.select_related("home_team", "away_team", "season", "referee")
    serializer_class = api.MatchSerializer
    filterset_class = MatchFilter
    ordering_fields = ["kickoff", "round", "created_at"]


class PerformanceViewSet(SafeViewSet):
    queryset = models.Performance.objects.select_related("match", "player", "team")
    serializer_class = api.PerformanceSerializer
    filterset_fields = ["match", "player", "team", "match__season"]
    ordering_fields = ["goals", "assists", "created_at"]

    def lock_domain(self):
        if not isinstance(self.request.data, Mapping):
            raise ValidationError("Expected a JSON object.")
        old = self.get_object() if self.action != "create" else None
        match_id = old.match_id if old else self.request.data.get("match")
        player_id = old.player_id if old else self.request.data.get("player")
        # Lock parent match before player or performance rows, consistently with cascade deletion.
        for model, value in [(models.Match, match_id), (models.Player, player_id)]:
            if value:
                value = serializers.UUIDField().run_validation(value)
                list(model.objects.select_for_update().filter(pk=value))
        super().lock_domain()


class NewsViewSet(SafeViewSet):
    queryset = models.News.objects.all()
    serializer_class = api.NewsSerializer
    search_fields = ["title"]
    ordering_fields = ["created_at", "updated_at"]

    def get_queryset(self):
        qs = super().get_queryset()
        return qs if self.request.user.is_staff else qs.filter(published=True)


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()


class HealthView(viewsets.ViewSet):
    @extend_schema(responses=HealthSerializer)
    def list(self, request):
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class SourceDatasetViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = models.SourceDataset.objects.all()
    serializer_class = api.SourceDatasetSerializer
    filterset_fields = ["season", "provider", "coverage"]
    ordering_fields = ["source_retrieved_at"]
