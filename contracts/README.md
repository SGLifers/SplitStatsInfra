# API contracts

SplitStatsInfra owns authoritative observation schemas, public/admin API definitions and compatibility fixtures. SGL pins the collector contract; SplitStatsWeb pins the public read contract. Consumers should not need matching releases or runtime access to this repository.

The [design's example envelope](../docs/stats-design.md#public-api) is illustrative, not a released production schema. Before implementation, publish an explicit schema version with timestamp/clock metadata, source provenance, finite numeric types/units, missing-value states, payload bounds, stable match/observation identity and idempotency rules. Keep supported older collector versions working across server upgrades.

Public read fixtures must demonstrate collected-history totals, source coverage, deterministic leaderboard ties and the latest-ten community history restriction. Tournament projections have an explicit event scope; private source/archive identifiers must not become public lookup routes. No finalized schema or generated client is present in this scaffold.
