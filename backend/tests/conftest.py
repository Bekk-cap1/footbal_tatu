from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from football.models import League, Match, Player, Season, Team


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def staff(client, db):
    client.force_authenticate(get_user_model().objects.create_user("editor", is_staff=True))
    return client


@pytest.fixture
def game(db):
    league = League.objects.create(name="University")
    season = Season.objects.create(
        league=league, name="2026", starts_on=date(2026, 1, 1), ends_on=date(2026, 12, 31)
    )
    home = Team.objects.create(name="Alpha")
    away = Team.objects.create(name="Beta")
    player = Player.objects.create(name="Ali", team=home, number=9)
    match = Match.objects.create(
        season=season,
        home_team=home,
        away_team=away,
        kickoff=timezone.now(),
        status="finished",
        home_score=2,
        away_score=1,
    )
    return match, player
