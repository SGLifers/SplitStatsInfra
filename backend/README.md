# Backend

Implement the AWS statistics service here, independently of SGL and SplitStatsWeb release schedules. The planned baseline is Python Lambda, consistent with SGL's existing sharing service; final runtime/dependency versions belong in the implementation's packaging and infrastructure.

The service owns authenticated intake, receipt status, canonical observations, player identity/aliases, indexing/recalculation and public read projections. Use separate handler/storage/domain modules as implementation grows. Queue delivery and client retries must be idempotent, including late enrichment and alias corrections.

Public handlers serve only approved totals, rankings, curated event projections and at most ten recent matches per player or gamemode. They do not expose historical canonical records or raw archive object URLs. Missing, inapplicable, ambiguous, conflicted and numeric zero remain distinct.

No handler implementation is present in this initial scaffold. Follow [the architecture](../docs/stats-design.md) and publish the contract before implementing consumers.
