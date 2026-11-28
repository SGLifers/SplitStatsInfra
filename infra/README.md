# Infrastructure

[template.json](template.json) defines Lambda/HTTP API, on-demand DynamoDB with PITR, retained private versioned S3 storage, processing/dead-letter queues, reconciliation, alarms and a statistics budget guard. Optional private S3/CloudFront web hosting serves SplitStatsWeb's separate build. The web bucket never contains private observations.

The existing SGL sharing stack owns the single $30 account-wide budget. This stack subscribes to its `BudgetCutoffTopicArn`; it does not create another budget. A pause blocks the API and stops queue consumption while retaining queued data. Explicit acknowledged resume is coordinated with sharing. Billing delays, storage and cached/static delivery mean the budget is not a hard cap.

Use [parameters.example.json](parameters.example.json) and the [deployment guide](../docs/deployment.md) on a credentialed operator machine. `scripts/deploy.py` verifies account and artifact-bucket ownership, checks both guards, preserves pauses and unspecified parameters, then waits for stack completion. Plan-only uses read-only AWS checks. CI never calls the deployment script.

Validate locally with `cfn-lint -r us-west-2 -t infra/template.json`. The production stack is deployed in us-west-2; see [the deployment record](../docs/deployment-2026-11-28.md) for verified endpoints and controls.
