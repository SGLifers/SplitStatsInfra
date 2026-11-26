# Backend

Python Lambda handlers in `handler.py` connect the source-aware domain modules in `splitstats/` to private S3, on-demand DynamoDB and SQS. `budget_guard.py` coordinates the statistics pause with the existing account budget topic. Importing a handler does not access AWS.

`model.py` validates observations and consolidates revisions; `service.py` owns intake, contributions, identity jobs and public snapshots; `store.py` provides in-memory and AWS adapters; `http.py` verifies SGL sessions and Discord roles; `api.py` routes public, authenticated admin and signed Discord requests.

Public reads expose sanitized projections and at most ten recent matches, without raw archive URLs or arbitrary historical match lookup. Changes replace prior contributions rather than adding observations twice. A per-guild lease condition fences writes; repair jobs process eight affected matches per invocation and retain pending work for reconciliation. Lease expiry rejects further writes and permits retry rather than overlapping writers.

See [API v1](../contracts/API.md), [local tests](../tests/README.md) and [operator deployment](../docs/deployment.md). No scoreboard capture or game-memory reader is included.
