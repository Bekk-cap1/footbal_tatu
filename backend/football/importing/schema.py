"""Validate an entire provider batch before any database mutation."""

from urllib.parse import urlsplit

from rest_framework import serializers

PROVIDERS = {"futsal.uz": {"futsal.uz"}, "uff": {"api.uff-uz.com", "www.uff-uz.com"}}


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict):
            unknown = set(data) - set(self.fields)
            if unknown:
                raise serializers.ValidationError({"unknown_fields": sorted(unknown)})
        return super().to_internal_value(data)


class Entity(StrictSerializer):
    id = serializers.RegexField(r"^[a-zA-Z0-9_-]{1,100}$")
    source_url = serializers.URLField(max_length=500)


class TeamInput(Entity):
    name = serializers.CharField(max_length=150)
    icon_url = serializers.URLField(required=False, allow_blank=True, default="")


class MatchInput(Entity):
    home_team = serializers.CharField(max_length=100)
    away_team = serializers.CharField(max_length=100)
    kickoff = serializers.DateTimeField()
    venue = serializers.CharField(max_length=200, allow_blank=True, default="")
    round = serializers.IntegerField(min_value=1, max_value=32767, allow_null=True, default=None)
    group_name = serializers.CharField(max_length=100, allow_blank=True, default="")
    is_knockout = serializers.BooleanField(default=False)
    is_technical = serializers.BooleanField(default=False)
    status = serializers.ChoiceField(choices=["scheduled", "live", "finished", "cancelled"])
    home_score = serializers.IntegerField(min_value=0, max_value=32767, allow_null=True)
    away_score = serializers.IntegerField(min_value=0, max_value=32767, allow_null=True)


class ReportedPlayer(StrictSerializer):
    external_player_id = serializers.UUIDField(format="hex_verbose")
    name = serializers.CharField(max_length=150)
    team_name = serializers.CharField(max_length=150)
    goals = serializers.IntegerField(min_value=0, allow_null=True)
    assists = serializers.IntegerField(min_value=0, allow_null=True)
    games = serializers.IntegerField(min_value=0, allow_null=True)


class TournamentInput(Entity):
    name = serializers.CharField(max_length=150)
    season_name = serializers.CharField(max_length=100)
    starts_on = serializers.DateField()
    ends_on = serializers.DateField()
    coverage = serializers.ChoiceField(choices=["complete", "partial", "metadata"])
    notes = serializers.CharField(max_length=5000)
    matches = MatchInput(many=True, max_length=5000)
    reported_player_statistics = ReportedPlayer(
        many=True, required=False, default=list, max_length=1000
    )


class BundleInput(StrictSerializer):
    schema_version = serializers.IntegerField(min_value=1, max_value=1)
    provider = serializers.ChoiceField(choices=list(PROVIDERS))
    retrieved_at = serializers.DateTimeField()
    method = serializers.ChoiceField(choices=["live_api", "indexed_snapshot"])
    teams = TeamInput(many=True, max_length=2000)
    tournaments = TournamentInput(many=True, max_length=50)

    def validate(self, attrs):
        hosts = PROVIDERS[attrs["provider"]]
        entities = list(attrs["teams"]) + list(attrs["tournaments"])
        all_matches = []
        team_ids = {team["id"] for team in attrs["teams"]}
        if len(team_ids) != len(attrs["teams"]):
            raise serializers.ValidationError("Duplicate team IDs.")
        ids = [t["id"] for t in attrs["tournaments"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Duplicate tournament IDs.")
        for tournament in attrs["tournaments"]:
            if tournament["ends_on"] < tournament["starts_on"]:
                raise serializers.ValidationError("Invalid season date range.")
            if tournament["coverage"] == "metadata" and tournament["matches"]:
                raise serializers.ValidationError("Metadata-only dataset must have no matches.")
            for match in tournament["matches"]:
                all_matches.append(match)
                if match["home_team"] not in team_ids or match["away_team"] not in team_ids:
                    raise serializers.ValidationError("Match refers to an unknown team.")
                if match["home_team"] == match["away_team"]:
                    raise serializers.ValidationError("A team cannot play itself.")
                scores = [match["home_score"], match["away_score"]]
                if match["status"] in ["live", "finished"]:
                    if None in scores:
                        raise serializers.ValidationError("Live/finished matches require scores.")
                elif any(score is not None for score in scores):
                    raise serializers.ValidationError("Unplayed matches cannot carry scores.")
        entities += all_matches
        if len({m["id"] for m in all_matches}) != len(all_matches):
            raise serializers.ValidationError("Duplicate match IDs across tournaments.")
        for entity in entities:
            parts = urlsplit(entity["source_url"])
            if (
                parts.scheme != "https"
                or parts.hostname not in hosts
                or parts.username
                or parts.password
            ):
                raise serializers.ValidationError("Source URL is outside the provider allowlist.")
            if parts.port not in [None, 443]:
                raise serializers.ValidationError("Unexpected source port.")
        return attrs
