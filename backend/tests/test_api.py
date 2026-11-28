import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from football.models import Match, News, Team

pytestmark = pytest.mark.django_db


def test_public_read_and_no_anonymous_write(client, game):
    assert client.get("/api/v1/matches/").status_code == 200
    assert client.post("/api/v1/teams/", {"name": "Intruder"}).status_code == 403


def test_regular_user_cannot_write(client):
    client.force_authenticate(get_user_model().objects.create_user("reader"))
    assert client.post("/api/v1/teams/", {"name": "Intruder"}).status_code == 403


def test_staff_crud_and_protected_delete(staff, game):
    match, _ = game
    response = staff.post("/api/v1/teams/", {"name": "Gamma"})
    assert response.status_code == 201, response.data
    assert (
        staff.patch(f"/api/v1/teams/{response.data['id']}/", {"city": "Tashkent"}).status_code
        == 200
    )
    assert staff.delete(f"/api/v1/teams/{response.data['id']}/").status_code == 204
    assert staff.delete(f"/api/v1/teams/{match.home_team_id}/").status_code == 400


@pytest.mark.parametrize(
    "payload",
    [
        {"home_score": None},
        {"status": "scheduled"},
        {"home_score": -1},
    ],
)
def test_invalid_result_rejected(staff, game, payload):
    match, _ = game
    assert staff.patch(f"/api/v1/matches/{match.pk}/", payload, format="json").status_code == 400


def test_self_match_rejected(staff, game):
    match, _ = game
    assert (
        staff.patch(
            f"/api/v1/matches/{match.pk}/", {"away_team": str(match.home_team_id)}
        ).status_code
        == 400
    )


def test_constraints_apply_outside_api(game):
    match, _ = game
    with pytest.raises(IntegrityError), transaction.atomic():
        Match.objects.filter(pk=match.pk).update(away_team=match.home_team)
    with pytest.raises(IntegrityError), transaction.atomic():
        Match.objects.filter(pk=match.pk).update(home_score=None)


def test_performance_validation_and_score_correction(staff, game):
    match, player = game
    data = {
        "match": str(match.pk),
        "player": str(player.pk),
        "team": str(player.team_id),
        "goals": 2,
    }
    response = staff.post("/api/v1/performances/", data)
    assert response.status_code == 201, response.data
    assert staff.patch(f"/api/v1/matches/{match.pk}/", {"home_score": 1}).status_code == 400
    assert staff.patch(f"/api/v1/matches/{match.pk}/", {"home_score": 3}).status_code == 200
    assert staff.post("/api/v1/performances/", data).status_code == 400
    assert (
        staff.patch(
            f"/api/v1/performances/{response.data['id']}/", {"team": str(match.away_team_id)}
        ).status_code
        == 400
    )


def test_wrong_team_player_and_excess_goals(staff, game):
    match, player = game
    data = {"match": str(match.pk), "player": str(player.pk), "team": str(match.away_team_id)}
    assert staff.post("/api/v1/performances/", data).status_code == 400
    data.update(team=str(player.team_id), goals=3)
    assert staff.post("/api/v1/performances/", data).status_code == 400
    data.update(team=str(Team.objects.create(name="Other").pk), goals=0)
    assert staff.post("/api/v1/performances/", data).status_code == 400


def test_draft_news_hidden(client, staff):
    news = News.objects.create(title="Draft", body="Private")
    staff.force_authenticate(None)
    assert client.get("/api/v1/news/").data["count"] == 0
    assert client.get(f"/api/v1/news/{news.pk}/").status_code == 404


def test_filters_pagination_and_query_count(client, game, django_assert_num_queries):
    match, _ = game
    with django_assert_num_queries(3):
        response = client.get("/api/v1/matches/", {"season": str(match.season_id)})
    assert response.data["count"] == 1
    assert response.data["results"][0]["home_team_detail"]["name"] == "Alpha"
    assert client.get("/api/v1/matches/?season=bad").status_code == 400
    assert client.get("/api/v1/matches/?status=scheduled").data["count"] == 0


def test_csrf_protects_session_writes(game):
    from rest_framework.test import APIClient

    user = get_user_model().objects.create_user("csrf-editor", is_staff=True)
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    assert client.post("/api/v1/teams/", {"name": "CSRF"}).status_code == 403


def test_match_team_and_date_filters(client, game):
    match, _ = game
    assert client.get("/api/v1/matches/", {"team": str(match.away_team_id)}).data["count"] == 1
    assert (
        client.get("/api/v1/matches/", {"team": str(Team.objects.create(name="Absent").pk)}).data[
            "count"
        ]
        == 0
    )
    assert client.get("/api/v1/matches/?kickoff_after=2100-01-01T00:00:00Z").data["count"] == 0
    assert client.get("/api/v1/matches/?kickoff_before=2000-01-01T00:00:00Z").data["count"] == 0
    assert client.get("/api/v1/matches/?kickoff_after=invalid").status_code == 400


def test_provenance_cannot_be_forged_via_public_api(staff):
    response = staff.post(
        "/api/v1/teams/", {"name": "Manual", "source_url": "https://fake.invalid/"}
    )
    assert response.status_code == 201
    assert response.data["source_url"] == ""
    assert staff.post("/api/v1/data-sources/", {}).status_code == 405
