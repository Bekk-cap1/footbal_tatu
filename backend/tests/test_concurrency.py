from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, connections
from rest_framework.test import APIClient

from football.models import Performance, Player
from football.serializers import PerformanceSerializer


@pytest.mark.django_db(transaction=True)
def test_concurrent_goals_cannot_exceed_match_score(game):
    if connection.vendor != "postgresql":
        pytest.skip("Row-lock behavior requires PostgreSQL")
    match, player = game
    second_player = Player.objects.create(name="Second", team=player.team, number=10)
    user = get_user_model().objects.create_user("concurrent-editor", is_staff=True)
    first_validated, release_first, second_started = Event(), Event(), Event()
    original = PerformanceSerializer.validate

    def controlled_validate(self, attrs):
        result = original(self, attrs)
        if attrs["player"].pk == player.pk:
            first_validated.set()
            assert release_first.wait(10)
        return result

    def write(player_id, is_second=False):
        try:
            client = APIClient()
            client.force_authenticate(user)
            if is_second:
                second_started.set()
            return client.post(
                "/api/v1/performances/",
                {
                    "match": str(match.pk),
                    "player": str(player_id),
                    "team": str(player.team_id),
                    "goals": 2,
                },
            ).status_code
        finally:
            connections.close_all()

    with (
        patch.object(PerformanceSerializer, "validate", controlled_validate),
        ThreadPoolExecutor(2) as pool,
    ):
        first = pool.submit(write, player.pk)
        assert first_validated.wait(10)
        second = pool.submit(write, second_player.pk, True)
        try:
            assert second_started.wait(10)
            # First write holds the parent row; second request must wait for its commit.
            from concurrent.futures import TimeoutError as FutureTimeout

            with pytest.raises(FutureTimeout):
                second.result(timeout=0.25)
        finally:
            release_first.set()
        assert first.result(timeout=10) == 201
        assert second.result(timeout=10) == 400
    assert Performance.objects.filter(match=match).count() == 1
