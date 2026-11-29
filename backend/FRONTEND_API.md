# Frontend API handoff

This is the contract implemented in this repository. JSON values/UUIDs below are
illustrative examples, not guaranteed existing records. Discover real IDs through
list endpoints. No frontend source was changed while creating this handoff.

## Swagger and base URLs

When the backend is running locally:

- API origin: `http://localhost:8000`
- REST prefix: `/api/v1/`
- Interactive Swagger UI: `http://localhost:8000/api/docs/`
- OpenAPI YAML: `http://localhost:8000/api/schema/`
- OpenAPI JSON: `http://localhost:8000/api/schema/?format=json`
- Shareable checked-in JSON: [openapi.json](openapi.json)
- Shareable checked-in YAML: [schema.yml](schema.yml)

The backend is not deployed to a public host yet. Replace localhost with the
backend deployment origin when one is available. The JSON file can be imported
into Swagger Editor or Postman without running this local server.
For runtime startup see README.md (HTTP) or OPERATIONS.md (full Redis/worker/Beat stack).

## Common rules

- Keep the trailing slash on every endpoint.
- Resource IDs and foreign keys are UUID strings. A team ID is not its name.
- Public GET requests require no token or login.
- Lists use the pagination envelope below. Details and season summary are single objects.
- Default page size is 25; `?page=2&page_size=50` changes it, with a maximum of 100.
- Sorting uses `?ordering=kickoff`, or `?ordering=-kickoff` for descending.
  Supported sort fields differ by resource. A UUID tiebreaker is added for stability.
- Datetimes are ISO 8601 with an offset; dates are `YYYY-MM-DD`. Parse timestamps,
  rather than slicing `updated_at` to obtain a match's time. Use `kickoff` for fixtures.
- `0` is a valid statistic/score. A null score means unknown/unplayed; do not turn it
  into zero or a random number. Empty image URLs need a frontend fallback.
- Every normal resource response includes read-only `source_external_id`,
  `source_url`, and `source_retrieved_at`. Manual records can have empty/null provenance.
- Treat news body and other strings as untrusted text; do not inject unsanitized HTML.

### Paginated list response

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "23793a50-fd3b-5ff9-a501-1288b60ae52f",
      "name": "Example Futsal League",
      "icon_url": "",
      "source_external_id": "",
      "source_url": "",
      "source_retrieved_at": null
    }
  ]
}
```

Use `response.results`, not `response.map(...)`. `next` and `previous` are URLs or
null. An empty list is `{ "count": 0, "next": null, "previous": null, "results": [] }`.

## Resource routes

For each row in this table:

- `GET /api/v1/<resource>/` lists records; `GET /api/v1/<resource>/<id>/` returns one.
- Staff can `POST` to the collection, `PUT`/`PATCH` a detail, or `DELETE` a detail.
- The exception is `data-sources`: GET only. Statistics/health are also read-only.

| Resource | Purpose | Filters/search | Sort fields |
| --- | --- | --- | --- |
| leagues | Competitions | `search` name | `name`, `created_at` |
| seasons | Dated edition of a league | `league` UUID | `starts_on`, `name` |
| teams | Team directory | `search` name/city | `name`, `created_at` |
| players | Current player/team/shirt number | `team`, `position`, `search` name | `name`, `number` |
| coaches | Coach directory | `team`, `search` name | `name` |
| referees | Referee directory | `search` name | `name` |
| matches | Fixtures and results | See match filters below | `kickoff`, `round`, `created_at` |
| performances | Per-player/per-match stats | `match`, `player`, `team`, `match__season` | `goals`, `assists`, `created_at` |
| news | News | `search` title | `created_at`, `updated_at` |
| data-sources | Import coverage/provenance | `season`, `provider`, `coverage` | `source_retrieved_at` |

### Match filters

```text
/api/v1/matches/?season=<uuid>&status=finished&ordering=-kickoff
/api/v1/matches/?season=<uuid>&status=scheduled&ordering=kickoff
/api/v1/matches/?team=<uuid>&page_size=10
/api/v1/matches/?season__league=<uuid>
/api/v1/matches/?group_name=A&is_knockout=false
/api/v1/matches/?kickoff_after=2026-12-01T00%3A00%3A00%2B05%3A00
```

Supported filters: `season`, `season__league`, `team` (either side), `home_team`,
`away_team`, `referee`, `status`, `round`, `group_name`, `is_knockout`,
`kickoff_after` (inclusive), `kickoff_before` (inclusive).
Use URLSearchParams so the `+` in time-zone offsets is encoded correctly.

## Resource JSON shapes

These are detail responses, or individual objects inside list `results`.
Source fields and IDs are read-only. For writes, send the writable fields only;
PATCH may contain just the changed fields. The full required/optional/nullability
contract for POST/PUT is in OpenAPI request schemas.

### leagues

`GET /api/v1/leagues/<id>/`

```json
{
  "id": "23793a50-fd3b-5ff9-a501-1288b60ae52f",
  "name": "Example Futsal League",
  "icon_url": "",
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

### seasons

`GET /api/v1/seasons/<id>/`

```json
{
  "id": "2e69172a-f3b1-5a02-b6b6-bed35a546126",
  "league": "23793a50-fd3b-5ff9-a501-1288b60ae52f",
  "name": "2026",
  "starts_on": "2026-01-01",
  "ends_on": "2026-12-31",
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

### teams

`GET /api/v1/teams/<id>/`

```json
{
  "id": "f7871c8a-16e4-53d5-a9f5-f16c42804fbb",
  "name": "Example Home",
  "icon_url": "",
  "city": "Tashkent",
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

### players

`GET /api/v1/players/<id>/`

```json
{
  "id": "c8d07fd7-c4a2-5523-bfa1-9b98558cd69c",
  "name": "Example Player",
  "team": "f7871c8a-16e4-53d5-a9f5-f16c42804fbb",
  "number": 9,
  "position": "forward",
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

### coaches

`GET /api/v1/coaches/<id>/`

```json
{
  "id": "26f460e1-845a-50b2-bed6-6e0398fac70e",
  "name": "Example Coach",
  "team": "f7871c8a-16e4-53d5-a9f5-f16c42804fbb",
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

Coaches do not expose games/cards statistics. Do not fabricate those columns.

### referees

`GET /api/v1/referees/<id>/`

```json
{
  "id": "e2020ebc-1b2d-5052-aec3-8ecb012b56cd",
  "name": "Example Referee",
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

Directory records do not contain totals. Use `/statistics/referees/` for season totals.

### matches

`GET /api/v1/matches/<id>/`

```json
{
  "id": "a5656197-997c-5988-ac0a-2a9a8d97bffd",
  "season": "2e69172a-f3b1-5a02-b6b6-bed35a546126",
  "home_team": "f7871c8a-16e4-53d5-a9f5-f16c42804fbb",
  "away_team": "cbf19294-96bd-5d9e-a35e-5d9be2b98e42",
  "home_team_detail": {
    "id": "f7871c8a-16e4-53d5-a9f5-f16c42804fbb",
    "name": "Example Home",
    "icon_url": "",
    "city": "Tashkent",
    "source_external_id": "",
    "source_url": "",
    "source_retrieved_at": null
  },
  "away_team_detail": {
    "id": "cbf19294-96bd-5d9e-a35e-5d9be2b98e42",
    "name": "Example Away",
    "icon_url": "",
    "city": "Tashkent",
    "source_external_id": "",
    "source_url": "",
    "source_retrieved_at": null
  },
  "referee": null,
  "kickoff": "2026-12-01T18:00:00+05:00",
  "venue": "Example sports hall",
  "group_name": "A",
  "is_knockout": false,
  "is_technical": false,
  "round": 1,
  "status": "finished",
  "home_score": 2,
  "away_score": 1,
  "updated_at": "2026-12-01T19:00:00+05:00",
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

`home_team` and `away_team` are UUIDs; use the nested `*_team_detail`
objects for display names and icons. Referee details can be resolved through the
referee directory when the referee ID is non-null.

Allowed status values: `scheduled`, `live`, `finished`, `cancelled`.
For `live`/`finished`, both scores are required nonnegative integers.
For `scheduled`/`cancelled`, both scores must be null. `round` can be null when
upstream round data is unavailable. `is_technical` marks an awarded/technical
result; `is_knockout` excludes the match from league standings.

### performances

`GET /api/v1/performances/<id>/`

```json
{
  "id": "0769f750-5258-526a-88e0-ba913644cd6c",
  "match": "a5656197-997c-5988-ac0a-2a9a8d97bffd",
  "player": "c8d07fd7-c4a2-5523-bfa1-9b98558cd69c",
  "team": "f7871c8a-16e4-53d5-a9f5-f16c42804fbb",
  "goals": 1,
  "assists": 0,
  "yellow_cards": 1,
  "red_cards": 0,
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

One record represents one player's appearance in one match. `team` is the
historical team snapshot, not necessarily the player's current team. Match/player/
team associations are immutable; changing them requires delete/recreate. Recorded
player goals cannot exceed the corresponding team score. Historical imports may
have no player records because the publisher did not provide lineups/events.

### news

`GET /api/v1/news/<id>/`

```json
{
  "id": "504d1fe6-619c-5971-b7bc-bb663f0bd00d",
  "title": "Example news headline",
  "body": "Example news text.",
  "photo": "",
  "published": true,
  "updated_at": "2026-11-29T10:00:00+05:00",
  "source_external_id": "",
  "source_url": "",
  "source_retrieved_at": null
}
```

Anonymous readers see only published entries; staff can also see drafts.

### data-sources

`GET /api/v1/data-sources/?season=<uuid>` returns a paginated list.

```json
{
  "id": "6be50902-d68d-5e93-a224-8f2cd20eca38",
  "season": "2e69172a-f3b1-5a02-b6b6-bed35a546126",
  "provider": "futsal.uz",
  "coverage": "partial",
  "method": "indexed_snapshot",
  "checksum": "0000000000000000000000000000000000000000000000000000000000000000",
  "match_count": 3,
  "reported_player_statistics": [],
  "notes": "Example of partial historical coverage.",
  "source_url": "https://futsal.uz/tournament/1049240/calendar",
  "source_retrieved_at": "2026-11-29T10:00:00+05:00",
  "source_external_id": "1049240"
}
```

Coverage values:

- `complete`: all match results for that source dataset; does not certify player-stat completeness.
- `partial`: only part of the competition's results are available.
- `metadata`: tournament information only, with no verified imported results.

`reported_player_statistics` may be an empty array. The checksum represents the
imported dataset, not an ETag for every API response. Retrieval timestamps do not
prove that a historical indexed page was updated recently.

## Statistics APIs

All statistics require `?season=<uuid>`; missing/malformed IDs return 400 and
unknown seasons return 404. They do not support the match-list filters. List
statistics support page/page_size. Group standings are already grouped by
`group_name`; fetch all required pages before building group tabs.

| GET endpoint | Response |
| --- | --- |
| `/api/v1/statistics/standings/?season=<uuid>` | Paginated group/team standings |
| `/api/v1/statistics/summary/?season=<uuid>` | One season summary object |
| `/api/v1/statistics/players/?season=<uuid>` | Paginated match-derived player totals |
| `/api/v1/statistics/referees/?season=<uuid>` | Paginated referee totals |
| `/api/v1/statistics/source-players/?season=<uuid>` | Paginated source-reported player aggregates with provenance |

Only finished matches count. Standings award 3 points per win and 1 per draw;
rank restarts within each group. Knockout matches are excluded from standings,
but finished knockout matches can contribute to overall summary/player totals.
Ties use goal difference, goals scored, team name and UUID. There are no
league-specific head-to-head or points-deduction rules.

### Standings result object

```json
{
  "rank": 1,
  "group_name": "A",
  "team_id": "f7871c8a-16e4-53d5-a9f5-f16c42804fbb",
  "team_name": "Example Home",
  "played": 3,
  "won": 2,
  "drawn": 1,
  "lost": 0,
  "goals_for": 8,
  "goals_against": 4,
  "goal_difference": 4,
  "points": 7
}
```

This object is inside `results`. `count` counts group/team rows, not matches.

### Season summary object

```json
{
  "played": 3,
  "home_wins": 1,
  "away_wins": 1,
  "draws": 1,
  "goals": 12,
  "goals_per_match": 4.0
}
```

This endpoint is not wrapped in `results`.

### Match-derived player statistics result object

```json
{
  "player_id": "c8d07fd7-c4a2-5523-bfa1-9b98558cd69c",
  "player_name": "Example Player",
  "appearances": 3,
  "goals": 5,
  "assists": 1,
  "yellow_cards": 1,
  "red_cards": 0
}
```

Rows sort by goals descending, then assists, player name and UUID. Appearance
counts require performance records. An empty list means no recorded player
breakdown; it does not mean every player had zero goals.

### Referee statistics result object

```json
{
  "referee_id": "e2020ebc-1b2d-5052-aec3-8ecb012b56cd",
  "referee_name": "Example Referee",
  "matches": 3,
  "yellow_cards": 4,
  "red_cards": 1
}
```

Cards are player cards recorded in that referee's finished matches. Coach
sanctions, suspensions and penalty counts are not supplied.

### Source-reported player statistics response

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "external_player_id": "b7e4779e-bb24-5d40-b58c-d388b2a7441e",
      "name": "Example Player",
      "team_name": "Example Home",
      "goals": 5,
      "assists": null,
      "games": 3
    }
  ],
  "provider": "uff",
  "source_url": "https://api.uff-uz.com/api/tournaments/2e69172a-f3b1-5a02-b6b6-bed35a546126",
  "source_retrieved_at": "2026-11-29T10:00:00+05:00",
  "description": "Source-reported aggregates; not inferred match performances."
}
```

These are separate from match-derived statistics. `assists`/`goals`/`games` can be
null. `games` retains the publisher's aggregate meaning. `external_player_id`
is not a local `/players/<id>/` identifier: importing aggregate totals does not
create local player/appearance records. This endpoint returns 404 if the season
exists but has no imported source dataset.

## Writes and authentication

The public frontend can read all published sports data without authentication.
Staff write operations use Django session cookies and CSRF; there is no JWT,
API-key login, JSON login, registration or token-refresh endpoint.

- `/api-auth/login/`: GET HTML login form and CSRF cookie; POST URL-encoded form.
- `/api-auth/logout/`: POST with session/CSRF; not a JSON logout resource.
- `/admin/`: staff account management and read-only sports-data inspection.
- Login success redirects to `/api/docs/`; login responses are HTML, not JSON.
- After login the CSRF token rotates. Use the latest `csrftoken` cookie in the
  `X-CSRFToken` header for POST/PUT/PATCH/DELETE. Session cookies are HTTP-only.
- Authenticated staff are required for writes; regular users cannot write.
- Current CORS permits configured public read origins but does not enable
  credentialed cross-origin writes. For a staff frontend, use a same-origin
  reverse/dev proxy for `/api/` and `/api-auth/`. Backend CORS, CSRF trusted origins
  and WebSocket origins are configured separately by the operator.

Example create-match JSON (omit read-only IDs/source/nested-team fields):

```json
{
  "season": "2e69172a-f3b1-5a02-b6b6-bed35a546126",
  "home_team": "f7871c8a-16e4-53d5-a9f5-f16c42804fbb",
  "away_team": "cbf19294-96bd-5d9e-a35e-5d9be2b98e42",
  "kickoff": "2026-12-01T18:00:00+05:00",
  "venue": "Example sports hall",
  "group_name": "A",
  "status": "scheduled"
}
```

Example PATCH to start a match:

```json
{
  "status": "live",
  "home_score": 0,
  "away_score": 0
}
```

Example PATCH to finish/correct it:

```json
{
  "status": "finished",
  "home_score": 2,
  "away_score": 1
}
```

Creating the hierarchy requires league -> season -> teams -> players/referees ->
match -> performances. Match participants must differ. Existing performance
records protect match participant/season changes and prevent returning a match
to an unplayed status. Referenced records cannot be deleted accidentally.

## Health APIs

`GET /api/v1/health/` and `GET /health/live/` both return a single object:

```json
{"status": "ok"}
```

The second route is an async process-liveness probe and is not included in the
DRF Swagger paths. Neither response is a database-readiness guarantee.

## Errors and status codes

| Status | Meaning |
| --- | --- |
| 200 | Successful read/update |
| 201 | Resource created; body is the created object |
| 204 | Deleted; body is empty, do not call response.json() |
| 400 | Invalid fields, business rules, filter or protected deletion |
| 403 | No staff session, insufficient permission or failed CSRF |
| 404 | Unknown object/season, missing source dataset or invalid page |
| 405 | Method not supported, such as POST to a read-only endpoint |
| 429 | Throttled; respect Retry-After |

Example validation error:

```json
{
  "away_team": [
    "A team cannot play itself."
  ]
}
```

Other errors use `{ "detail": "..." }`. Validation may use `non_field_errors`
or `__all__` in addition to field names; display returned messages rather than
assuming one fixed error key. Limits are 120 anonymous requests/minute and 600
session-user requests/minute. Login locks after five failures for one hour.

## Live WebSocket updates

URL: `ws://localhost:8000/ws/seasons/<season-uuid>/matches/`.
Use `wss://` when the deployed backend uses HTTPS. The browser supplies Origin
automatically; the operator must allow the frontend's exact origin.
Redis, Celery worker and Beat must be running for live events.

Initial message:

```json
{
  "type": "subscribed",
  "season": "2e69172a-f3b1-5a02-b6b6-bed35a546126"
}
```

Change hint:

```json
{
  "type": "matches.changed",
  "event_id": "a159c126-661c-5388-8ed2-178a6f33db63",
  "season": "2e69172a-f3b1-5a02-b6b6-bed35a546126",
  "match": "a5656197-997c-5988-ac0a-2a9a8d97bffd",
  "operation": "match.updated"
}
```

Operations currently include `match.created`, `match.updated`, `match.deleted`,
`match.moved` and `performance.changed`. Refetch REST data after subscription,
on a change hint and after reconnect. Deduplicate event IDs; delivery may repeat
or arrive out of order. Messages are hints, not complete match objects or a
replayable changefeed. Beat normally checks pending events every five seconds;
this is not an immediate-delivery guarantee.

Do not send client messages over this socket: any client-supplied text/binary
message closes it with 1008. Unknown season closes with 4404. Connections recycle
after an hour with 1012; reconnect with backoff. Rejected origins fail the handshake.

## Mapping the existing frontend

| Old external response usage | New backend field/endpoint |
| --- | --- |
| Raw array / data.map(...) | Paginated `data.results` |
| `team1` / `team2` objects | `home_team_detail` / `away_team_detail` |
| `team1_goals`, `score.team1_score` | `home_score` |
| `team2_goals`, `score.team2_score` | `away_score` |
| `updated_at` or `time` used for match schedule | `kickoff` |
| `name` used as match title | Compose title from the two team names |
| `league.name` embedded in a match | Match `season` -> season `league` -> league directory |
| `lap` / hardcoded venue map | `group_name`, `round`, `venue`, `is_knockout` |
| last10matches | `/api/v1/matches/?status=finished&ordering=-kickoff&page_size=10` |
| leaguelist | `/api/v1/leagues/` |
| allnews | `/api/v1/news/` |
| referee_list | `/api/v1/referees/`, with `/statistics/referees/` for totals |
| coach_list | `/api/v1/coaches/` |
| Random fallback statistics | Actual API values, or an honest empty/unavailable state |

There are no legacy `/home/...` aliases. No socials, stadiums, transfers,
suspensions, media galleries or public account-management APIs were added.
The old footer socials request needs frontend configuration or a separate backend
feature; do not call an invented `/socials/` endpoint. Celery/Beat are internal
services and do not expose public import/task-control endpoints.

## Data coverage to show in the UI

The bundled historical dataset has three tournaments, nine teams and 13 results:
CAFA has all ten published results, Talabalar has three verified TATU fixtures,
and AFC has tournament metadata only. Player/referee/coach/news collections can
be empty where the source did not publish those records. Inspect `data-sources`
before labeling a table as an official complete final table. The current federation
feed is a different tournament and is imported only when explicitly selected.
See SOURCES.md for provenance and availability limits.

## Minimal public fetch example

```js
const API_ORIGIN = 'http://localhost:8000';
const url = new URL('/api/v1/matches/', API_ORIGIN);
url.search = new URLSearchParams({
  season: selectedSeasonId,
  status: 'finished',
  ordering: '-kickoff',
  page_size: '10',
}).toString();
const response = await fetch(url);
if (!response.ok) throw new Error(`API request failed: ${response.status}`);
const { results, count, next } = await response.json();
```

Recommended UI lookup flow: leagues -> seasons filtered by selected league ->
matches/statistics filtered by selected season. Cache directory objects by UUID
in frontend state to resolve foreign keys. Keep API origin configurable; do not
reuse the retired hardcoded external API origin.
