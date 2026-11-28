import copy
import io
import json
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from django.core.exceptions import ValidationError as ModelValidationError
from django.core.management import call_command
from django.db import IntegrityError
from rest_framework.exceptions import ValidationError

from football.importing.service import identity, import_bundle
from football.importing.uff import ProviderError, UffClient, normalize
from football.management.commands.import_futsal_snapshot import DEFAULT_SNAPSHOT
from football.models import League, Match, Performance, Player, Season, SourceDataset, Team

pytestmark = pytest.mark.django_db


@pytest.fixture
def bundle():
    return json.loads(DEFAULT_SNAPSHOT.read_text(encoding="utf-8"))


@pytest.fixture
def uff_payload():
    return json.loads((Path(__file__).parent / "fixtures" / "uff_tournament.json").read_text())


def test_snapshot_import_repeatable_and_statistics_are_original(bundle, client):
    first = import_bundle(bundle)
    assert first["matches"] == 13
    assert first["teams"] == 9
    assert first["tournaments"] == 3
    assert import_bundle(bundle)["seasons"] == first["seasons"]
    assert Match.objects.count() == 13
    assert League.objects.count() == 3
    assert Team.objects.count() == 9
    cafa = identity("futsal.uz", "season", "1049397")
    stats = client.get(f"/api/v1/statistics/standings/?season={cafa}").data["results"]
    assert stats[0]["team_name"] == "I.R IRAN-W"
    assert (stats[0]["played"], stats[0]["points"], stats[0]["goals_for"]) == (4, 12, 34)
    assert client.get(f"/api/v1/statistics/summary/?season={cafa}").data["goals"] == 68
    assert client.get(f"/api/v1/statistics/players/?season={cafa}").data["count"] == 0
    sources = client.get("/api/v1/data-sources/").data["results"]
    assert {row["coverage"] for row in sources} == {"complete", "partial", "metadata"}
    game = client.get("/api/v1/matches/").data["results"][0]
    assert game["source_url"].startswith("https://futsal.uz/match/")
    assert game["source_external_id"]
    assert game["source_retrieved_at"]


def test_dry_run_and_command_leave_no_data(bundle):
    assert import_bundle(bundle, dry_run=True)["dry_run"] is True
    assert Match.objects.count() == League.objects.count() == Team.objects.count() == 0
    output = io.StringIO()
    call_command("import_futsal_snapshot", dry_run=True, stdout=output)
    assert json.loads(output.getvalue())["matches"] == 13
    assert SourceDataset.objects.count() == 0


@pytest.mark.parametrize(
    "kind", ["invalid_match", "unknown_team", "duplicate_match", "bad_url", "unknown_field"]
)
def test_invalid_batch_rejected_before_writes(bundle, kind):
    game = bundle["tournaments"][0]["matches"][0]
    if kind == "invalid_match":
        game["home_score"] = -1
    elif kind == "unknown_team":
        game["home_team"] = "unknown"
    elif kind == "duplicate_match":
        bundle["tournaments"][2]["matches"].append(copy.deepcopy(game))
    elif kind == "bad_url":
        game["source_url"] = "http://127.0.0.1/private"
    else:
        game["unrecognized_upstream_field"] = 10
    with pytest.raises(ValidationError):
        import_bundle(bundle)
    assert Match.objects.count() == League.objects.count() == Team.objects.count() == 0


def test_failure_late_in_batch_rolls_back_everything(bundle):
    Team.objects.create(name="TATU")  # Manual identity must not be silently merged by name.
    with pytest.raises((ModelValidationError, IntegrityError)):
        import_bundle(bundle)
    assert Team.objects.count() == 1
    assert League.objects.count() == Match.objects.count() == 0


def test_editorial_changes_protected_and_explicit_override(bundle):
    import_bundle(bundle)
    match = Match.objects.get(source_external_id="4637121")
    match.home_score = 8
    match.save()
    with pytest.raises(ValidationError, match="edited locally"):
        import_bundle(bundle)
    match.refresh_from_db()
    assert match.home_score == 8
    import_bundle(bundle, force=True)
    match.refresh_from_db()
    assert match.home_score == 7


def test_old_snapshot_cannot_replace_newer_data(bundle):
    import_bundle(bundle)
    bundle["retrieved_at"] = "2020-01-01T00:00:00Z"
    with pytest.raises(ValidationError, match="newer dataset"):
        import_bundle(bundle)


def test_provider_correction_respects_existing_performances(bundle):
    import_bundle(bundle)
    match = Match.objects.get(source_external_id="4637121")
    player = Player.objects.create(name="Recorded scorer", team=match.home_team, number=9)
    Performance.objects.create(match=match, player=player, team=player.team, goals=7)
    bundle["tournaments"][0]["matches"][1]["home_score"] = 6
    with pytest.raises(ModelValidationError):
        import_bundle(bundle, force=True)
    match.refresh_from_db()
    assert match.home_score == 7


def test_live_adapter_with_recorded_official_json(uff_payload, client):
    def respond(request):
        assert request.url.host == "api.uff-uz.com"
        assert request.headers["X-Language"] == "en"
        return httpx.Response(200, json=uff_payload)

    with UffClient(transport=httpx.MockTransport(respond)) as uff_client:
        payload = uff_client.bundle(uff_payload["data"]["uuid"])
    result = import_bundle(payload)
    assert result["matches"] == 2
    assert Team.objects.count() == 12
    assert Match.objects.filter(status="finished").count() == 2
    source = SourceDataset.objects.get()
    assert source.method == "live_api"
    assert (
        source.reported_player_statistics[0]["name"]
        == uff_payload["data"]["stats"]["scorers"][0]["name"]
    )
    assert source.reported_player_statistics[0]["assists"] is None
    assert Performance.objects.count() == 0
    endpoint = f"/api/v1/statistics/source-players/?season={result['seasons'][0]}"
    response = client.get(endpoint)
    assert response.status_code == 200
    assert response.data["provider"] == "uff"
    assert response.data["results"][0]["goals"] == source.reported_player_statistics[0]["goals"]


@pytest.mark.parametrize(
    "status,content_type,body",
    [
        (503, "application/json", "{}"),
        (302, "application/json", "{}"),
        (200, "text/html", "<html>gateway</html>"),
        (200, "application/json", "{broken"),
        (200, "application/json", "{}"),
    ],
)
def test_provider_failure_is_closed(status, content_type, body):
    def respond(request):
        return httpx.Response(status, headers={"content-type": content_type}, content=body)

    with UffClient(transport=httpx.MockTransport(respond)) as client, pytest.raises(ProviderError):
        client.tournaments()
    assert League.objects.count() == 0


def test_response_size_is_bounded(monkeypatch):
    monkeypatch.setattr("football.importing.uff.MAX_BYTES", 10)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"data": "too much data"})
    )
    with UffClient(transport=transport) as client, pytest.raises(ProviderError, match="5 MiB"):
        client.tournaments()


def test_upcoming_zero_score_is_not_a_finished_result(uff_payload):
    data = uff_payload["data"]
    data["upcoming_games"] = [data["past_games"].pop()]
    payload = normalize(data, str(UUID(data["uuid"])))
    assert payload["tournaments"][0]["matches"][-1]["status"] == "scheduled"
    assert payload["tournaments"][0]["matches"][-1]["home_score"] is None


def test_live_sync_command_is_dry_runnable(monkeypatch, uff_payload):
    monkeypatch.setattr(
        UffClient,
        "bundle",
        lambda self, tournament_id: normalize(uff_payload["data"], str(tournament_id)),
    )
    output = io.StringIO()
    call_command(
        "sync_uff", tournament=UUID(uff_payload["data"]["uuid"]), dry_run=True, stdout=output
    )
    assert json.loads(output.getvalue())["matches"] == 2
    assert Season.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_sync_waits_for_editor_and_preserves_the_edit(bundle):
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import TimeoutError as FutureTimeout
    from threading import Event
    from unittest.mock import patch

    from django.contrib.auth import get_user_model
    from django.db import connection, connections
    from rest_framework.test import APIClient

    from football.serializers import MatchSerializer

    if connection.vendor != "postgresql":
        pytest.skip("Import/editor locking requires PostgreSQL")
    import_bundle(bundle)
    match = Match.objects.get(source_external_id="4637121")
    user = get_user_model().objects.create_user("import-editor", is_staff=True)
    validated, release, started = Event(), Event(), Event()
    original = MatchSerializer.validate

    def pause(self, attrs):
        result = original(self, attrs)
        validated.set()
        assert release.wait(10)
        return result

    def edit():
        try:
            client = APIClient()
            client.force_authenticate(user)
            return client.patch(f"/api/v1/matches/{match.pk}/", {"home_score": 8}).status_code
        finally:
            connections.close_all()

    def sync():
        try:
            started.set()
            with pytest.raises(ValidationError, match="edited locally"):
                import_bundle(bundle)
        finally:
            connections.close_all()

    with patch.object(MatchSerializer, "validate", pause), ThreadPoolExecutor(2) as pool:
        editor = pool.submit(edit)
        assert validated.wait(10)
        importer = pool.submit(sync)
        try:
            assert started.wait(10)
            with pytest.raises(FutureTimeout):
                importer.result(timeout=0.25)
        finally:
            release.set()
        assert editor.result(timeout=10) == 200
        importer.result(timeout=10)
    match.refresh_from_db()
    assert match.home_score == 8
