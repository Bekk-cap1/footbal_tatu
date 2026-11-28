import json

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from football.importing.service import import_bundle
from football.management.commands.import_futsal_snapshot import DEFAULT_SNAPSHOT
from football.models import Match, MatchEvent, Performance

pytestmark = pytest.mark.django_db


def test_match_validation_aggregates_performances_in_two_queries(game, django_assert_num_queries):
    match, _ = game
    with django_assert_num_queries(2):
        match.clean()


def test_unchanged_import_avoids_validation_writes_and_notifications():
    payload = json.loads(DEFAULT_SNAPSHOT.read_text(encoding="utf-8"))
    import_bundle(payload)
    events = MatchEvent.objects.count()
    with CaptureQueriesContext(connection) as queries:
        import_bundle(payload)
    assert Match.objects.count() == 13
    assert MatchEvent.objects.count() == events
    assert len(queries) < 150


def test_zero_goal_appearance_prevents_return_to_unplayed_status(staff, game):
    match, player = game
    Performance.objects.create(match=match, player=player, team=player.team)
    response = staff.patch(
        f"/api/v1/matches/{match.pk}/",
        {"status": "scheduled", "home_score": None, "away_score": None},
        format="json",
    )
    assert response.status_code == 400


def test_match_page_query_budget_does_not_grow_with_rows(client, game, django_assert_num_queries):
    match, _ = game
    Match.objects.bulk_create(
        [
            Match(
                season=match.season,
                home_team=match.home_team,
                away_team=match.away_team,
                kickoff=match.kickoff,
            )
            for _ in range(60)
        ]
    )
    with django_assert_num_queries(2):
        response = client.get("/api/v1/matches/?page_size=50")
    assert response.status_code == 200
    assert len(response.data["results"]) == 50
    assert response.data["results"][0]["home_team_detail"]["name"] == "Alpha"


def test_match_windows_keep_stable_pages_and_filters(client, game):
    match, _ = game
    Match.objects.bulk_create(
        [
            Match(
                season=match.season,
                home_team=match.home_team,
                away_team=match.away_team,
                kickoff=match.kickoff,
            )
            for _ in range(12)
        ]
    )
    first = client.get("/api/v1/matches/?ordering=kickoff&page_size=5").data
    second = client.get("/api/v1/matches/?ordering=kickoff&page_size=5&page=2").data
    first_ids = {row["id"] for row in first["results"]}
    second_ids = {row["id"] for row in second["results"]}
    assert len(first_ids) == len(second_ids) == 5
    assert first_ids.isdisjoint(second_ids)
    assert client.get("/api/v1/matches/?status=finished").data["count"] == 1
    assert client.get("/api/v1/matches/?page=999").status_code == 404
