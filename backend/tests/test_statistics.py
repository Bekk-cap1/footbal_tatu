import uuid

import pytest
from django.utils import timezone

from football.models import Match, Performance, Player, Referee, Season

pytestmark = pytest.mark.django_db


def url(kind, match):
    return f"/api/v1/statistics/{kind}/?season={match.season_id}"


def test_standings_only_finished_and_constant_queries(client, game, django_assert_num_queries):
    match, _ = game
    Match.objects.create(
        season=match.season,
        home_team=match.away_team,
        away_team=match.home_team,
        kickoff=timezone.now(),
        status="finished",
        home_score=0,
        away_score=0,
    )
    Match.objects.create(
        season=match.season,
        home_team=match.home_team,
        away_team=match.away_team,
        kickoff=timezone.now(),
        status="live",
        home_score=99,
        away_score=0,
    )
    with django_assert_num_queries(2):
        response = client.get(url("standings", match))
    assert response.status_code == 200, response.data
    alpha, beta = response.data["results"]
    assert (alpha["played"], alpha["points"], alpha["goals_for"], alpha["goal_difference"]) == (
        2,
        4,
        2,
        1,
    )
    assert (beta["played"], beta["points"], beta["goals_for"], beta["goal_difference"]) == (
        2,
        1,
        1,
        -1,
    )
    assert alpha["rank"] == 1


def test_summary_and_corrections(staff, game):
    match, _ = game
    summary = staff.get(url("summary", match)).data
    assert summary == {
        "played": 1,
        "home_wins": 1,
        "away_wins": 0,
        "draws": 0,
        "goals": 3,
        "goals_per_match": 3.0,
    }
    assert staff.patch(f"/api/v1/matches/{match.pk}/", {"home_score": 1}).status_code == 200
    assert staff.get(url("summary", match)).data["draws"] == 1
    assert staff.get(url("standings", match)).data["results"][0]["points"] == 1


def test_player_and_referee_stats_do_not_multiply_joins(client, game):
    match, player = game
    referee = Referee.objects.create(name="Official")
    match.referee = referee
    match.save()
    Performance.objects.create(
        match=match, player=player, team=player.team, goals=2, yellow_cards=1
    )
    other = Player.objects.create(team=match.away_team, name="Opponent", number=10)
    Performance.objects.create(match=match, player=other, team=other.team, goals=1, red_cards=1)
    leaders = client.get(url("players", match)).data["results"]
    assert leaders[0]["player_name"] == "Ali"
    assert leaders[0]["goals"] == 2
    assert leaders[0]["appearances"] == 1
    officials = client.get(url("referees", match)).data["results"]
    assert officials[0]["matches"] == 1
    assert officials[0]["yellow_cards"] == 1
    assert officials[0]["red_cards"] == 1
    # Transfers cannot rewrite the recorded match team or erase historical goals.
    player.team = other.team
    player.number = 11
    player.save()
    assert client.get(url("players", match)).data["results"][0]["goals"] == 2


def test_empty_season_and_isolation(client, game):
    match, _ = game
    season = Season.objects.create(
        league=match.season.league,
        name="Empty",
        starts_on=match.season.starts_on,
        ends_on=match.season.ends_on,
    )
    response = client.get(f"/api/v1/statistics/summary/?season={season.pk}")
    assert response.data["played"] == 0
    assert response.data["goals_per_match"] == 0.0
    assert client.get(f"/api/v1/statistics/standings/?season={season.pk}").data["count"] == 0


@pytest.mark.parametrize("kind", ["standings", "players", "summary", "referees"])
def test_statistics_require_valid_existing_season(client, kind):
    endpoint = f"/api/v1/statistics/{kind}/"
    assert client.get(endpoint).status_code == 400
    assert client.get(endpoint + "?season=oops").status_code == 400
    assert client.get(endpoint + f"?season={uuid.uuid4()}").status_code == 404
    assert client.post(endpoint).status_code in [403, 405]


def test_unplayed_teams_and_deterministic_ties(client, game):
    match, _ = game
    Match.objects.filter(pk=match.pk).update(status="scheduled", home_score=None, away_score=None)
    teams = client.get(url("standings", match)).data["results"]
    assert [row["team_name"] for row in teams] == ["Alpha", "Beta"]
    assert all(row["played"] == row["points"] == 0 for row in teams)
    page = client.get(url("standings", match) + "&page_size=1&page=2")
    assert len(page.data["results"]) == 1
    assert page.data["results"][0]["rank"] == 2


def test_groups_are_ranked_independently_and_knockout_excluded(client, game):
    match, _ = game
    Match.objects.filter(pk=match.pk).update(group_name="A")
    Match.objects.create(
        season=match.season,
        home_team=match.home_team,
        away_team=match.away_team,
        kickoff=timezone.now(),
        status="finished",
        home_score=0,
        away_score=1,
        group_name="B",
    )
    Match.objects.create(
        season=match.season,
        home_team=match.home_team,
        away_team=match.away_team,
        kickoff=timezone.now(),
        status="finished",
        home_score=20,
        away_score=0,
        group_name="Final",
        is_knockout=True,
    )
    rows = client.get(url("standings", match)).data["results"]
    assert len(rows) == 4
    assert [row["rank"] for row in rows] == [1, 2, 1, 2]
    assert rows[0]["team_name"] == "Alpha"
    assert rows[2]["team_name"] == "Beta"
    assert sum(row["goals_for"] for row in rows) == 4
