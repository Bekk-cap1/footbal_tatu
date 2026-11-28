# Query verification

Measured on 2026-11-29 against a disposable PostgreSQL 18 container. The calendar
fixture contained 40,000 synthetic matches split evenly across two seasons. The
query fetched 25 matches in one season, with the other season containing newer
kickoffs. No customer/application database was used for profiling.

| Operation | Before | After |
| --- | --- | --- |
| Existing match validation | 5 SQL queries | 2 SQL queries |
| Unchanged historical import (13 results / 9 teams) | 326 SQL queries | 76 SQL queries |
| Notifications emitted by unchanged import | 13 | 0 |
| Calendar data SELECT | 3.796 ms | 0.747 ms |
| Grouped standings SELECT | 26.9 ms | 19.612 ms |

These timings are individual diagnostic EXPLAIN ANALYZE observations, not a
production throughput claim. Cache state was not controlled. Regression tests
assert correct results, stable pages and query budgets, not fragile timing limits.

## Resulting implementation

- Match validation uses one original-record lookup and one grouped performance
  aggregate, including zero-goal appearances. It preserves score and participant
  checks and rejects unplayed statuses while any performance records remain.
- Stable ordering adds a UUID tiebreaker. Calendar pagination limits an ID subquery
  before loading wide match/team rows in the same SQL statement. A season/kickoff/
  UUID index supplies that narrow window, avoiding scans past newer other-season
  results. The API retains its count plus data query budget and pagination format.
- Standings keep one UNION query and separate groups. Partial covering indexes
  supply each team's status and scores for non-knockout fixtures. EXPLAIN showed
  index-only scans on both standings indexes. Counting non-null finished scores
  is equivalent to counting finished matches under the score database constraint.
- List serializers that only need foreign-key IDs no longer join unused parent
  tables. Match lists still eager-load the two serialized team objects. A 50-row
  page remains two queries; statistics lookups select only the season PK.
- Repeat imports compare facts before full validation/save. Unchanged facts only
  refresh provenance timestamps, preserving local-edit protection and producing
  no false match events. Changed records still use complete domain validation.
- PostgreSQL indexes are created/dropped concurrently in a non-atomic migration.
  SQLite uses standard development DDL. Both migration directions were exercised
  on the disposable PostgreSQL profiling database; fresh migrations are also
  verified by the test suite on PostgreSQL and SQLite.

The extra indexes trade storage and write work for these reads. Deep calendar
pages still use OFFSET; adopting cursor pagination would require an API contract
change. Statistics are recalculated from the database, so corrections remain
visible immediately and Redis cannot serve stale score totals.
