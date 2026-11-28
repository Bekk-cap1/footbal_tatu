from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models
from rest_framework import serializers

from .models import (
    Coach,
    League,
    Match,
    News,
    Performance,
    Player,
    Referee,
    Season,
    SourceDataset,
    Team,
)


class ProvenanceSerializer(serializers.ModelSerializer):
    def build_standard_field(self, field_name, model_field):
        field_class, kwargs = super().build_standard_field(field_name, model_field)
        if isinstance(model_field, models.PositiveSmallIntegerField):
            # Keep the API contract identical on SQLite and production PostgreSQL.
            kwargs.update(min_value=0, max_value=32767)
        return field_class, kwargs

    def get_fields(self):
        fields = super().get_fields()
        fields["source_external_id"] = serializers.CharField(read_only=True)
        fields["source_url"] = serializers.URLField(read_only=True)
        fields["source_retrieved_at"] = serializers.DateTimeField(read_only=True)
        return fields


class ValidatedSerializer(ProvenanceSerializer):
    def validate(self, attrs):
        instance = self.Meta.model()
        if self.instance:
            # Do not mutate the live instance until validation succeeds.
            for field in self.Meta.model._meta.concrete_fields:
                setattr(instance, field.attname, getattr(self.instance, field.attname))
        if self.instance:
            instance._state.adding = False
            instance._state.db = self.instance._state.db
        for key, value in attrs.items():
            setattr(instance, key, value)
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        return attrs


class LeagueSerializer(ValidatedSerializer):
    class Meta:
        model = League
        fields = ["id", "name", "icon_url"]


class SeasonSerializer(ValidatedSerializer):
    class Meta:
        model = Season
        fields = ["id", "league", "name", "starts_on", "ends_on"]


class TeamSerializer(ValidatedSerializer):
    class Meta:
        model = Team
        fields = ["id", "name", "icon_url", "city"]


class PlayerSerializer(ValidatedSerializer):
    class Meta:
        model = Player
        fields = ["id", "name", "team", "number", "position"]


class CoachSerializer(ValidatedSerializer):
    class Meta:
        model = Coach
        fields = ["id", "name", "team"]


class RefereeSerializer(ValidatedSerializer):
    class Meta:
        model = Referee
        fields = ["id", "name"]


class MatchSerializer(ValidatedSerializer):
    home_team_detail = TeamSerializer(source="home_team", read_only=True)
    away_team_detail = TeamSerializer(source="away_team", read_only=True)

    class Meta:
        model = Match
        fields = [
            "id",
            "season",
            "home_team",
            "away_team",
            "home_team_detail",
            "away_team_detail",
            "referee",
            "kickoff",
            "venue",
            "group_name",
            "is_knockout",
            "is_technical",
            "round",
            "status",
            "home_score",
            "away_score",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]


class PerformanceSerializer(ValidatedSerializer):
    class Meta:
        model = Performance
        fields = ["id", "match", "player", "team", "goals", "assists", "yellow_cards", "red_cards"]


class NewsSerializer(ValidatedSerializer):
    class Meta:
        model = News
        fields = ["id", "title", "body", "photo", "published", "updated_at"]
        read_only_fields = ["updated_at"]


class SourceDatasetSerializer(ProvenanceSerializer):
    class Meta:
        model = SourceDataset
        fields = [
            "id",
            "season",
            "provider",
            "coverage",
            "method",
            "checksum",
            "match_count",
            "reported_player_statistics",
            "notes",
            "source_url",
            "source_retrieved_at",
        ]
        read_only_fields = fields
