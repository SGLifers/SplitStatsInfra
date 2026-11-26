# Validation plan

Add executable tests alongside the backend, contract, import and infrastructure implementation. There is no runtime implementation or claimed automated test suite in this initial design scaffold.

Required behavioral coverage includes duplicate/lost-ack intake, out-of-order enrichment, revision-aware totals, concurrent updates, crash recovery, alias collision/effective dates, rare historical repairs, distinct missing/zero states and private/public authorization boundaries.

Use at least eleven matches to verify that all eligible contributions count in totals while only the newest ten are exposed per player/gamemode, including late arrivals and recent-list refills after identity corrections. Curated event fixtures should preserve the reviewed six-match tournament, its four scoreboard-covered matches and nonduplicating imports. Budget/infrastructure tests must preserve pauses and the single planned $30 account-wide budget.

Tests use synthetic or approved sanitized fixtures, never real player credentials or game-save locations. See [the implementation acceptance plan](../docs/stats-design.md#implementation-order-and-acceptance).
