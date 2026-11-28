from uuid import uuid4

import pytest
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.test import AsyncClient

from config.asgi import application
from football.events import season_group

pytestmark = [pytest.mark.asyncio, pytest.mark.django_db(transaction=True)]


def socket(season_id, origin=b"http://localhost:5173"):
    headers = [(b"origin", origin)] if origin else []
    return WebsocketCommunicator(application, f"/ws/seasons/{season_id}/matches/", headers=headers)


async def test_subscription_receives_only_public_match_hint(game):
    match, _ = game
    client = socket(match.season_id)
    connected, _ = await client.connect()
    assert connected
    assert await client.receive_json_from() == {
        "type": "subscribed",
        "season": str(match.season_id),
    }
    event = {
        "type": "matches.changed",
        "event_id": str(uuid4()),
        "season": str(match.season_id),
        "match": str(match.pk),
        "operation": "match.updated",
    }
    await get_channel_layer().group_send(season_group(match.season_id), event)
    assert await client.receive_json_from() == event
    await client.disconnect()


@pytest.mark.parametrize(
    "origin", [b"https://attacker.invalid", b"http://localhost.evil:5173", None]
)
async def test_origin_allowlist_rejects_cross_site_connections(game, origin):
    match, _ = game
    client = socket(match.season_id, origin)
    assert (await client.connect())[0] is False
    await client.disconnect()


async def test_unknown_season_is_rejected():
    client = socket(uuid4())
    connected, code = await client.connect()
    assert connected is False
    assert code == 4404
    await client.disconnect()


async def test_websocket_cannot_mutate_results(game):
    match, _ = game
    client = socket(match.season_id)
    assert (await client.connect())[0]
    await client.receive_json_from()
    await client.send_json_to({"home_score": 999})
    assert (await client.receive_output())["code"] == 1008
    await client.disconnect()


async def test_other_season_event_is_not_delivered(game):
    match, _ = game
    client = socket(match.season_id)
    assert (await client.connect())[0]
    await client.receive_json_from()
    await get_channel_layer().group_send(season_group(uuid4()), {"type": "matches.changed"})
    assert await client.receive_nothing(timeout=0.05)
    await client.disconnect()


async def test_async_liveness_route():
    client = AsyncClient()
    response = await client.get("/health/live/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert (await client.post("/health/live/")).status_code == 405
