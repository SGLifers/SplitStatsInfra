# SplitStatsInfra

Backend, contracts and AWS infrastructure for SplitGate Lifers statistics. [SGL](https://github.com/SGLifers/SGL) collects observations; this service stores, indexes and serves them; [SplitStatsWeb](https://github.com/SGLifers/SplitStatsWeb) renders the public dashboard and tournament archive. [SGL-Discord-Bot](https://github.com/SGLifers/SGL-Discord-Bot) forwards signed administrator commands.

The statistics service is deployed in **us-west-2**. The [public dashboard](https://sglifers.github.io/SplitStatsWeb/) uses its API, and the SGL Discord application serves signed, administrator-only commands. See [the deployment record](docs/deployment-2026-11-28.md). Native postgame scoreboard enrichment supports TDM, FFA, KOTH and Takedown using the validated capture profile. See [scoreboard mappings, seasons and rollout](docs/native-scoreboards.md).

## Behavior

- Authenticated, actor-bound intake, immutable private S3 observations, durable receipts and idempotent SQS processing.
- On-demand DynamoDB contributions and precomputed public totals/rankings; latest **ten** matches per player or gamemode. Older contributions stay private for repairs.
- Discord identity links and Unicode-normalized original/log aliases, including automatic 20-character truncation with collision checks. New aliases backfill unambiguous history by default. The administrator web page provides private observed-name/member review and previewed bulk linking. Administrator repair jobs use checkpointed batches; bots are excluded.
- Unknown/missing/conflicted values remain distinct from zero. Raw log scores never become inferred kills, damage or XP.
- Reviewed tournament imports retain separate event totals and preserve missing scoreboard coverage. The original static archive remains usable independently.
- A statistics budget guard subscribes to the existing sharing budget topic. The deployed account-wide budget is $30, with alerts above $15/$24/$30. The estimated statistics cost is $3–7/month, with a $10 planning allowance inside that account budget. These are estimates, not spending caps.

## Agent handoff

Read [the self-contained continuation notes](docs/agent-handoff.md) for the permanent SGLifers repositories, corrected commit identities, tested implementations and recoverable Git bundles. The private djcowchaser repositories remain unchanged staging snapshots; the current bundles use the corrected permanent history.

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

The permanent repository is `SGLifers/SplitStatsInfra`. The private `djcowchaser` repository is a staging snapshot. AWS resource identities do not depend on the GitHub owner.
