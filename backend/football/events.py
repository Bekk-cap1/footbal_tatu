from channels.layers import get_channel_layer


def season_group(season_id):
    return f"season.{season_id}"


async def broadcast_events(events):
    layer = get_channel_layer()
    for event in events:
        await layer.group_send(
            season_group(event.season_id),
            {
                "type": "matches.changed",
                "event_id": str(event.pk),
                "season": str(event.season_id),
                "match": str(event.match_id) if event.match_id else None,
                "operation": event.operation,
            },
        )
