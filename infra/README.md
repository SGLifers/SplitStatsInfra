# Infrastructure

Versioned AWS infrastructure and operator deployment scripts belong here. Planned resources include HTTP API/Lambda, on-demand DynamoDB, private S3 observation/projection storage, SQS processing/dead letter queues and bounded monitoring. Hosting resources may serve SplitStatsWeb's separately built frontend assets, but frontend source and builds remain owned by that repository.

Use `us-west-2` unless deployment configuration explicitly chooses otherwise. Require an explicit account/profile and validate the caller before changes. Separate frontend deployment permissions from backend/indexer/archive permissions. Never store credentials or generated deployment outputs in Git.

The existing SGL sharing stack owns the account-wide budget. Plan its increase from the repository's current $10 default to $30/month, retaining actual-cost alerts at $15/$24/$30 and explicit operator-controlled resume. Extend coordinated pause coverage to statistics resources before launch; a separate stack must not create a competing account-wide budget. Billing delays and continuing storage costs mean this is not a hard cap.

No deployable template or automatic deployment is included in this initial scaffold. See [the architecture](../docs/stats-design.md#account-budget-plan) and [cost model](../docs/stats-costs.md).
