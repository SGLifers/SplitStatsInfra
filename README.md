# SplitStatsInfra

Backend and AWS infrastructure for SplitGate Lifers statistics. SGL collects observations; SplitStatsInfra stores, indexes and serves them; SplitStatsWeb renders the public dashboard and tournament pages.

This initial repository contains the agreed design and implementation structure. API handlers, deployable infrastructure and production contract schemas are not implemented yet. No AWS resources are created by opening or cloning it.

The backend repository is currently hosted at [djcowchaser/SplitStatsInfra](https://github.com/djcowchaser/SplitStatsInfra), with transfer to the SGLifers organization planned later. SGL and SplitStatsWeb remain in their existing repositories.

## Responsibilities

- Authenticated observation intake with durable receipts and idempotent processing.
- Private S3 archives, DynamoDB persistence, indexing and precomputed public read models.
- Player/Discord links and admin-managed aliases, with matching historical stats backfilled by default and rare historical reindex jobs.
- Public totals, leaderboards and the latest ten matches per player or gamemode.
- Curated tournament imports in an event scope separate from community totals.
- Versioned API contracts consumed independently by SGL and SplitStatsWeb.
- AWS deployment, monitoring, recovery and coordination with the existing account budget controls.

## Repository layout

| Directory | Purpose |
| --- | --- |
| [backend](backend/README.md) | Intake/read/admin handlers, indexing and storage adapters |
| [infra](infra/README.md) | AWS resources, deployment and operational configuration |
| [contracts](contracts/README.md) | Authoritative schemas, API definitions and compatibility fixtures |
| [imports/tournaments](imports/tournaments/README.md) | Reproducible import tooling and manifests |
| [tests](tests/README.md) | Backend, contract, import and infrastructure validation |
| [docs](docs/stats-design.md) | Architecture, source evidence and cost projections |

## Related repositories

- [SGL](https://github.com/SGLifers/SGL): Windows collector, SQLite outbox, upload client and collection controls.
- [SplitStatsWeb](https://github.com/SGLifers/SplitStatsWeb): frontend only, including the existing Super Sweats KOTH tournament page.
- [SGL Discord Bot](https://github.com/SGLifers/SGL-Discord-Bot): proposed thin command adapter; this service owns canonical alias records.
- [SplitgateHost](https://github.com/djcowchaser/SplitgateHost): the reviewed collection reference; access may be restricted.

## Design and budget

Read [the architecture](docs/stats-design.md), [source review](docs/stats-source-review.md), [cost projections](docs/stats-costs.md) and [implementation readiness notes](docs/implementation-readiness.md). The preferred AWS region is `us-west-2`, with on-demand DynamoDB and lightweight Lambda processing. The modeled service cost is $3–7/month, with a $10/month statistics planning allowance within the planned $30/month account-wide budget. Those figures are estimates, not hard spending caps.

Historical contributions remain private for totals and repairs even after they leave the public latest-ten lists. Identified bot players are excluded from public player statistics and leaderboards. Tournament data is explicitly event-scoped. Missing statistics remain unknown rather than becoming zeros. The first collector uses game logs; scoreboard/memory metrics can arrive as later observations.

SGL's Hosting tab will offer **Collect stats** when opening a lobby, enabled by default for each new lobby. That choice controls collection for the lobby session; actual match collection still requires verified game/log hosting evidence.

Implementation starts by validating real sanitized Windows host logs and publishing a concrete versioned contract. Keep secrets, raw game logs, local databases, generated private data and deployment outputs out of Git. Deployments require an explicit target AWS account/profile and must preserve existing budget pauses; no workflow in this initial scaffold deploys automatically.
