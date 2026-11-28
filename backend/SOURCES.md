# Futsal sources and coverage

## Sport and competitions identified from the frontend

`src/components/Header/Header.jsx` names Talabalar Ligasi, AFC women's futsal and
CAFA women's futsal under 2025. `src/components/Header/Header.scss` loads a
`futsal.uz` header image; Home/Referee/Coach components call `apiv2.uzllf.uz`.
No frontend files were changed.

The primary tournament pages match those exact competitions:

| Competition | Primary source | Bundled coverage |
| --- | --- | --- |
| Talabalar Ligasi 2025 | https://futsal.uz/tournament/1049240/calendar | Partial: three verified TATU fixtures, not final group standings |
| AFC Women's Futsal Asian Cup China 2025 | https://futsal.uz/tournament/1049393/calendar | Metadata only; final scores not verified |
| CAFA Women's Futsal Championship 2025 | https://futsal.uz/tournament/1049397/calendar | All ten published round-robin results; no player lineups/events |

The checked-in `football/data/futsal_2025.json` contains factual tournament
metadata and results extracted from publicly indexed versions of those primary
pages on 2026-11-29 (Asia/Tashkent). It is explicitly an **indexed historical
snapshot**, not a fresh live feed or a copy of article/news prose. Each result
and team retains its primary source URL and external ID. The pages do not state
a time zone; displayed kickoff times use an explicit Asia/Tashkent assumption.
The metadata notes disclose this. Publication/index dates may be older than the
retrieval date; a retrieval timestamp does not certify live source freshness.

Examples independently visible on the primary match pages:

- https://futsal.uz/match/4637121 - TATU 7-4 TIU, 12 March 2025.
- https://futsal.uz/match/4637130 - O'TA 0-3 TATU, 15 March 2025, technical result.
- https://futsal.uz/match/4629677 - Tajikistan W 1-10 Iran W, 16 February 2025.

The archived CAFA player-statistics page has an empty player list:
https://futsal.uz/tournament/1049397/stats . Empty local performance statistics are
therefore intentional. We do not create players, assists, appearances, coaches,
referee counts or card events from match scorelines alone. Partial coverage is
available through `/api/v1/data-sources/`; consult it before presenting totals as
an official final table. Standings separate groups and exclude knockout games.

## Availability observed on 2026-11-29

- `apiv2.uzllf.uz` did not resolve in direct requests.
- Direct `futsal.uz` requests returned security gateway responses (HTTP 468/403).
  TLS verification and access controls were not disabled or bypassed.
- The federation's current site, https://www.uff-uz.com/en/tournaments , uses the
  public JSON endpoint https://api.uff-uz.com/api/tournaments . It was accessible
  with normal verified HTTPS and currently listed **Oliy liga 2026**. It did not
  list the three historical frontend competitions. This is a distinct source,
  never silently substituted for Talabalar/AFC/CAFA.

## Historical import

From backend, after `uv sync --locked` and `uv run python manage.py migrate`:

```sh
uv run python manage.py import_futsal_snapshot --dry-run
uv run python manage.py import_futsal_snapshot
```

The default snapshot produces three seasons, nine teams and thirteen matches.
The snapshot travels in Git, while local database files and credentials remain
ignored. A new checkout can reproduce the import without the retired API.
A normalized, operator-reviewed replacement JSON can be supplied using `--file`.
It must meet the versioned schema in `football/importing/schema.py`, including
provider host allowlists, explicit scores/statuses, coverage and source timestamps.
There is no assertion that all historical fixtures have been recovered. A full
historical/live refresh of these three competitions requires an accessible
publisher feed or an authorized export; the current old API cannot supply it.

## Live federation synchronization (explicit choice)

```sh
uv run python manage.py sync_uff --list
uv run python manage.py sync_uff --tournament f8bd6313-42c5-438c-830f-4e987874800f --dry-run
# Remove --dry-run only when you want that selected tournament in the database.
```

The live dry run fetched twelve real teams and 63 published Oliy Liga 2026
matches. That tournament was **not** inserted into the local frontend-competition
database. The provider normalizer uses `past_games[*].starts_at`; its calendar
widget supplied conflicting dates. It withholds corrupted venue strings, leaves
unavailable rounds null and does not infer groups from that widget. Upcoming
fixtures are scheduled, never treated as completed merely because scores are zero.

Source-reported scorer totals are stored separately from match-level performance
records and available at `/api/v1/statistics/source-players/?season=<uuid>` after
an applied live import. `games` retains the publisher's aggregate field meaning;
missing assists remain null. The normalizer does not distribute these totals
across individual matches or invent shirt numbers or lineups.

For an intentional refresh, rerun the selected command. Celery Beat now runs
when the Beat service is started. External refreshes only run for UUIDs explicitly
listed in `UFF_SYNC_TOURNAMENTS`; the default list is empty. Imports are transactional, repeatable and protect local editorial
changes. `--force-source` is an explicit override for those edits, not for domain
constraints or a newer source snapshot. Missing upstream entries are retained;
removal/reconciliation requires an operator decision. The source endpoint is
publicly readable; verify publisher terms before broader redistribution or
high-frequency polling.
