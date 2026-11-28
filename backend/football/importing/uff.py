"""Read-only adapter for the public API used by www.uff-uz.com itself."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
from django.utils import timezone

BASE_URL = "https://api.uff-uz.com/api"
MAX_BYTES = 5 * 1024 * 1024


class ProviderError(Exception):
    pass


class UffClient:
    def __init__(self, *, transport=None):
        self.client = httpx.Client(
            base_url=BASE_URL + "/",
            timeout=httpx.Timeout(20, connect=5),
            follow_redirects=False,
            trust_env=False,
            transport=transport or httpx.HTTPTransport(retries=2),
            headers={
                "Accept": "application/json",
                "X-Language": "en",
                "User-Agent": "TATU-Futsal-Backend/1.0 (read-only synchronization)",
            },
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.client.close()

    def get(self, path):
        # Paths are generated internally, never taken from remote pagination/next URLs.
        try:
            with self.client.stream("GET", path) as response:
                response.raise_for_status()
                if "application/json" not in response.headers.get("content-type", ""):
                    raise ProviderError("Provider did not return JSON.")
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise ProviderError("Provider response exceeds the 5 MiB limit.")
                import json

                payload = json.loads(body)
                if not isinstance(payload, dict) or "data" not in payload:
                    raise ProviderError("Provider response has no data envelope.")
                return payload["data"]
        except (httpx.HTTPError, ValueError) as exc:
            # Do not log response bodies or accidentally leak proxy configuration.
            raise ProviderError(
                f"Provider request failed ({type(exc).__name__}). No data imported."
            ) from exc

    def tournaments(self):
        rows = self.get("tournaments")
        if not isinstance(rows, list) or len(rows) > 1000:
            raise ProviderError("Invalid tournament list.")
        return rows

    def bundle(self, tournament_id):
        tournament_id = str(UUID(str(tournament_id)))
        data = self.get(f"tournaments/{tournament_id}")
        try:
            return normalize(data, tournament_id)
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError("Provider tournament schema changed; no data imported.") from exc


def normalize(data, tournament_id):
    if str(UUID(data["uuid"])) != tournament_id:
        raise ValueError("Tournament ID mismatch")
    source_url = f"{BASE_URL}/tournaments/{tournament_id}"
    teams = []
    names = {}
    for row in data["teams"]:
        team_id = str(UUID(row["uuid"]))
        if row["name"] in names:
            raise ValueError("Ambiguous team name")
        names[row["name"]] = team_id
        teams.append(
            {
                "id": team_id,
                "name": row["name"],
                "icon_url": row.get("logo") or "",
                "source_url": source_url,
            }
        )
    matches = []
    for collection, status in [("past_games", "finished"), ("upcoming_games", "scheduled")]:
        for row in data[collection]:
            kickoff = datetime.fromisoformat(row["starts_at"])
            if kickoff.tzinfo is None:
                kickoff = kickoff.replace(tzinfo=ZoneInfo("Asia/Tashkent"))
            venue = row.get("hall_id") or ""
            if not isinstance(venue, str) or "\ufffd" in venue:
                venue = ""
            matches.append(
                {
                    "id": str(UUID(row["uuid"])),
                    "source_url": source_url,
                    "home_team": names[row["home_team_name"]],
                    "away_team": names[row["away_team_name"]],
                    "kickoff": kickoff.isoformat(),
                    "venue": venue,
                    "status": status,
                    "home_score": row["home_score"] if status == "finished" else None,
                    "away_score": row["away_score"] if status == "finished" else None,
                }
            )
    players = []
    for row in data.get("stats", {}).get("scorers", []):
        players.append(
            {
                "external_player_id": str(UUID(row["uuid"])),
                "name": row["name"],
                "team_name": row["team"]["name"],
                "goals": row.get("goals"),
                "assists": row.get("assists"),
                "games": row.get("games"),
            }
        )
    return {
        "schema_version": 1,
        "provider": "uff",
        "method": "live_api",
        "retrieved_at": timezone.now().isoformat(),
        "teams": teams,
        "tournaments": [
            {
                "id": tournament_id,
                "name": data["name"],
                "season_name": str(data["season"]),
                "starts_on": data["start_date"],
                "ends_on": data["end_date"],
                "source_url": source_url,
                "coverage": "partial",
                "notes": "Live published records from the federation API. "
                "Coverage is not assumed complete. "
                "Kickoff uses starts_at, not the inconsistent calendar dates. Naive timestamps "
                "are interpreted as Asia/Tashkent; corrupted venue strings are withheld. "
                "Player totals are source-reported aggregates, not match performances. "
                "No group or round is inferred from the calendar widget.",
                "matches": matches,
                "reported_player_statistics": players,
            }
        ],
    }
