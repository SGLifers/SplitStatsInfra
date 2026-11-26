# SplitStatsInfra

Backend, contracts and AWS infrastructure for SplitGate Lifers statistics. [SGL](https://github.com/SGLifers/SGL) collects observations; this service stores, indexes and serves them; [SplitStatsWeb](https://github.com/SGLifers/SplitStatsWeb) renders the public dashboard and tournament archive. [SGL-Discord-Bot](https://github.com/SGLifers/SGL-Discord-Bot) forwards signed administrator commands.

The initial implementation is locally tested and has **not been deployed to AWS**. Collection starts with game logs. Scoreboard and memory extraction remain future collectors; their metric names and enrichment contract are supported. Real Windows host logs and live AWS/Discord integration still need a pilot.

## Behavior

- Authenticated, actor-bound intake, immutable private S3 observations, durable receipts and idempotent SQS processing.
- On-demand DynamoDB contributions and precomputed public totals/rankings; latest **ten** matches per player or gamemode. Older contributions stay private for repairs.
- Discord identity links and exact Unicode-normalized aliases. New aliases backfill unambiguous history by default. Administrator repair jobs use checkpointed batches; bots are excluded.
- Unknown/missing/conflicted values remain distinct from zero. Raw log scores never become inferred kills, damage or XP.
- Reviewed tournament imports retain separate event totals and preserve missing scoreboard coverage. The original static archive remains usable independently.
- A statistics budget guard subscribes to the existing sharing budget topic. The account-wide source default is $30, with alerts above $15/$24/$30; no live budget change has occurred. The estimated statistics cost is $3–7/month, with a $10 planning allowance inside that account budget. These are estimates, not spending caps.

## Agent handoff

Read [the self-contained continuation notes](docs/agent-handoff.md) for the delivered private staging repositories, exact tested commits and recoverable Git bundles for SGL, SplitStatsWeb and SGL-Discord-Bot. SGL, SplitStatsWeb and SGL-Discord-Bot are now pushed to main in their private djcowchaser repositories; the bundles remain a recovery fallback.

## Local validation

Use Python 3.13 in an isolated environment:

```sh
python -m venv .venv
# Activate the environment, then:
pip install -r requirements-dev.txt
PYTHONPATH=backend python -m unittest discover -s tests -v
cfn-lint -r us-west-2 -t infra/template.json
python scripts/package.py --output artifacts/splitstats.zip
```

Tests use synthetic data and Moto/mocks, without AWS credentials. The package targets Lambda Python 3.13 ARM64. `scripts/serve-local.py` runs an isolated in-memory API for frontend development; its development identity bypass exists only in that script.

## Repository layout

| Directory | Purpose |
| --- | --- |
| [backend](backend/README.md) | Intake/read/admin handlers, indexing and storage adapters |
| [infra](infra/README.md) | CloudFormation and operator configuration |
| [contracts](contracts/README.md) | Versioned observation schema, API and compatibility fixtures |
| [imports/tournaments](imports/tournaments/README.md) | Repeatable, reviewed event conversion |
| [tests](tests/README.md) | Backend, contract, import, budget and deployment validation |
| [docs/deployment.md](docs/deployment.md) | Credentialed-machine deployment and pilot handoff |

Read [the architecture](docs/stats-design.md), [source evidence](docs/stats-source-review.md), [cost comparison](docs/stats-costs.md) and [implementation status](docs/implementation-readiness.md). The default region is `us-west-2`. CI validates and packages only; AWS deployment is an explicit operator action. Keep credentials, raw logs, databases and generated private data out of Git.

This repository is initially hosted under `djcowchaser`, with transfer to SGLifers planned. AWS resource identities do not depend on that GitHub owner.
