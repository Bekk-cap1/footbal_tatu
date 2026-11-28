"""Statistics are derived from authoritative records, so corrections need no cache invalidation."""

from django.db.models import Count, F, Q, Sum
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response

from .importing.schema import ReportedPlayer
from .models import Match, Performance, Season, SourceDataset
from .pagination import StandardPagination


class SeasonQuery(serializers.Serializer):
    season = serializers.UUIDField()


class StandingSerializer(serializers.Serializer):
    rank = serializers.IntegerField()
    group_name = serializers.CharField(allow_blank=True)
    team_id = serializers.UUIDField()
    team_name = serializers.CharField()
    played = serializers.IntegerField()
    won = serializers.IntegerField()
    drawn = serializers.IntegerField()
    lost = serializers.IntegerField()
    goals_for = serializers.IntegerField()
    goals_against = serializers.IntegerField()
    goal_difference = serializers.IntegerField()
    points = serializers.IntegerField()


class PlayerStatsSerializer(serializers.Serializer):
    player_id = serializers.UUIDField()
    player_name = serializers.CharField()
    appearances = serializers.IntegerField()
    goals = serializers.IntegerField()
    assists = serializers.IntegerField()
    yellow_cards = serializers.IntegerField()
    red_cards = serializers.IntegerField()


class SummarySerializer(serializers.Serializer):
    played = serializers.IntegerField()
    home_wins = serializers.IntegerField()
    away_wins = serializers.IntegerField()
    draws = serializers.IntegerField()
    goals = serializers.IntegerField()
    goals_per_match = serializers.FloatField()


class RefereeStatsSerializer(serializers.Serializer):
    referee_id = serializers.UUIDField()
    referee_name = serializers.CharField()
    matches = serializers.IntegerField()
    yellow_cards = serializers.IntegerField()
    red_cards = serializers.IntegerField()


season_parameter = OpenApiParameter("season", str, required=True, description="Season UUID")


class SeasonStatistics(GenericAPIView):
    pagination_class = StandardPagination
    filter_backends = []

    def get_season(self):
        query = SeasonQuery(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return get_object_or_404(Season.objects.only("pk"), pk=query.validated_data["season"])

    def paginated(self, rows):
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)


class StandingsView(SeasonStatistics):
    serializer_class = StandingSerializer

    @extend_schema(parameters=[season_parameter], responses=StandingSerializer(many=True))
    def get(self, request):
        season = self.get_season()
        matches = Match.objects.filter(season=season, is_knockout=False).order_by()
        table = {}
        # UNION ALL keeps both sides in one database snapshot during score corrections.
        grouped = []
        for side, opponent in [("home", "away"), ("away", "home")]:
            played = Q(status=Match.Status.FINISHED)
            own, other = f"{side}_score", f"{opponent}_score"
            grouped.append(
                matches.values(
                    "group_name", team_id=F(f"{side}_team_id"), team_name=F(f"{side}_team__name")
                ).annotate(
                    played=Count(own, filter=played),
                    won=Count(own, filter=played & Q(**{f"{own}__gt": F(other)})),
                    drawn=Count(own, filter=played & Q(**{own: F(other)})),
                    lost=Count(own, filter=played & Q(**{f"{own}__lt": F(other)})),
                    goals_for=Sum(own, filter=played, default=0),
                    goals_against=Sum(other, filter=played, default=0),
                )
            )
        for row in grouped[0].union(grouped[1], all=True).order_by():
            team = (row["group_name"], row["team_id"])
            result = table.setdefault(
                team,
                dict(
                    team_id=row["team_id"],
                    group_name=row["group_name"],
                    team_name=row["team_name"],
                    played=0,
                    won=0,
                    drawn=0,
                    lost=0,
                    goals_for=0,
                    goals_against=0,
                ),
            )
            for field in ["played", "won", "drawn", "lost", "goals_for", "goals_against"]:
                result[field] += row[field]
        for row in table.values():
            row["goal_difference"] = row["goals_for"] - row["goals_against"]
            row["points"] = row["won"] * 3 + row["drawn"]
        rows = sorted(
            table.values(),
            key=lambda r: (
                r["group_name"],
                -r["points"],
                -r["goal_difference"],
                -r["goals_for"],
                r["team_name"],
                str(r["team_id"]),
            ),
        )
        ranks = {}
        for row in rows:
            group = row["group_name"]
            ranks[group] = ranks.get(group, 0) + 1
            row["rank"] = ranks[group]
        return self.paginated(rows)


class PlayerStatsView(SeasonStatistics):
    serializer_class = PlayerStatsSerializer

    @extend_schema(parameters=[season_parameter], responses=PlayerStatsSerializer(many=True))
    def get(self, request):
        rows = (
            Performance.objects.filter(
                match__season=self.get_season(), match__status=Match.Status.FINISHED
            )
            .order_by()
            .values("player_id")
            .annotate(
                player_name=F("player__name"),
                appearances=Count("id"),
                goals=Sum("goals"),
                assists=Sum("assists"),
                yellow_cards=Sum("yellow_cards"),
                red_cards=Sum("red_cards"),
            )
            .order_by("-goals", "-assists", "player_name", "player_id")
        )
        return self.paginated(rows)


class SummaryView(SeasonStatistics):
    serializer_class = SummarySerializer

    @extend_schema(parameters=[season_parameter], responses=SummarySerializer)
    def get(self, request):
        row = Match.objects.filter(
            season=self.get_season(), status=Match.Status.FINISHED
        ).aggregate(
            played=Count("id"),
            home_wins=Count("id", filter=Q(home_score__gt=F("away_score"))),
            away_wins=Count("id", filter=Q(away_score__gt=F("home_score"))),
            draws=Count("id", filter=Q(home_score=F("away_score"))),
            goals=Sum(F("home_score") + F("away_score"), default=0),
        )
        row["goals_per_match"] = round(row["goals"] / row["played"], 2) if row["played"] else 0.0
        return Response(self.get_serializer(row).data)


class RefereeStatsView(SeasonStatistics):
    serializer_class = RefereeStatsSerializer

    @extend_schema(parameters=[season_parameter], responses=RefereeStatsSerializer(many=True))
    def get(self, request):
        rows = (
            Match.objects.filter(
                season=self.get_season(), status=Match.Status.FINISHED, referee__isnull=False
            )
            .order_by()
            .values("referee_id")
            .annotate(
                referee_name=F("referee__name"),
                matches=Count("id", distinct=True),
                yellow_cards=Sum("performances__yellow_cards", default=0),
                red_cards=Sum("performances__red_cards", default=0),
            )
            .order_by("-matches", "referee_name", "referee_id")
        )
        return self.paginated(rows)


class SourcePlayerPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ReportedPlayer(many=True)
    provider = serializers.CharField()
    source_url = serializers.URLField()
    source_retrieved_at = serializers.DateTimeField()
    description = serializers.CharField()


class SourcePlayerStatsView(SeasonStatistics):
    serializer_class = ReportedPlayer

    @extend_schema(
        parameters=[
            season_parameter,
            OpenApiParameter("page", int),
            OpenApiParameter("page_size", int),
        ],
        responses=SourcePlayerPageSerializer,
    )
    def get(self, request):
        dataset = get_object_or_404(
            SourceDataset.objects.only(
                "provider", "source_url", "source_retrieved_at", "reported_player_statistics"
            ),
            season=self.get_season(),
        )
        response = self.paginated(dataset.reported_player_statistics)
        response.data.update(
            provider=dataset.provider,
            source_url=dataset.source_url,
            source_retrieved_at=dataset.source_retrieved_at.isoformat(),
            description="Source-reported aggregates; not inferred match performances.",
        )
        return response
