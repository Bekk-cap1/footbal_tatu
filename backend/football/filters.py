import django_filters
from django.db.models import Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field

from .models import Match, Team


class MatchFilter(django_filters.FilterSet):
    team = django_filters.ModelChoiceFilter(queryset=Team.objects.all(), method="filter_team")
    kickoff_after = django_filters.IsoDateTimeFilter(field_name="kickoff", lookup_expr="gte")
    kickoff_before = django_filters.IsoDateTimeFilter(field_name="kickoff", lookup_expr="lte")

    class Meta:
        model = Match
        fields = [
            "group_name",
            "is_knockout",
            "season",
            "season__league",
            "home_team",
            "away_team",
            "referee",
            "status",
            "round",
        ]

    @extend_schema_field(OpenApiTypes.UUID)
    def filter_team(self, queryset, name, value):
        return queryset.filter(Q(home_team=value) | Q(away_team=value))
