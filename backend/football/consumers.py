import asyncio
from contextlib import suppress

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .events import season_group
from .models import Season


class SeasonMatchesConsumer(AsyncJsonWebsocketConsumer):
    """Public read-only invalidation hints for one existing season."""

    async def connect(self):
        self.season_id = self.scope["url_route"]["kwargs"]["season_id"]
        exists = await database_sync_to_async(Season.objects.filter(pk=self.season_id).exists)()
        if not exists:
            await self.close(code=4404)
            return
        self.group = season_group(self.season_id)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        self.lifetime = asyncio.create_task(self.expire_connection())
        await self.send_json({"type": "subscribed", "season": str(self.season_id)})

    async def receive(self, text_data=None, bytes_data=None):
        # Do not decode or execute client-supplied actions. Mutations use CSRF-protected REST.
        await self.close(code=1008)

    async def matches_changed(self, event):
        await self.send_json(event)

    async def expire_connection(self):
        await asyncio.sleep(3600)
        await self.close(code=1012)

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(self.group, self.channel_name)
        if hasattr(self, "lifetime"):
            self.lifetime.cancel()
            with suppress(asyncio.CancelledError):
                await self.lifetime
