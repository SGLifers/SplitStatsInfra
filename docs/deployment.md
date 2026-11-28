# Operator deployment and verification

The initial production rollout is complete; see [the verified deployment record](deployment-2026-11-28.md). CI still builds/tests and uploads a Lambda package artifact only. Use the following steps for explicit updates or a new environment on an operator's credentialed machine. Replace placeholders locally; secrets and private identity/log data never belong in Git or chat.

## Prepare the account and package

1. Use the named AWS profile for the intended account and `us-west-2`. Inspect existing sharing/bot outputs and the live budget/guard state before changing them.
2. Update the existing SGL sharing stack with `-MonthlyBudgetUsd 30`, a monitored budget email and its existing configuration. The new source default is 30. This remains the single account-wide budget, with actual-cost alerts above $15/$24/$30. Retain any existing pause. `BudgetCutoffTopicArn` is now an output for the statistics subscription; do not create another account budget.
3. Install `requirements-dev.txt` in an isolated environment and run the tests/template validation. Build `python scripts/package.py --output artifacts/splitstats.zip`, or download the checked CI `splitstats-arm64` artifact. The package targets Python 3.13 arm64; this step needs package-download access but no AWS credentials.
4. Copy `infra/parameters.example.json` to an ignored operator file, such as `artifacts/parameters.json`. Fill the guild ID, existing bot secret ARN, shared cutoff topic ARN, admin/host policy and monitored email. The secret ARN is a reference; its bot token remains in Secrets Manager. Configure the Discord application's public key for command signature verification. Keep `StatisticsEnabled` false initially.
5. Choose an existing private code-artifact bucket in the verified account. The deploy script checks caller account and expected bucket owner, validates the template, checks the sharing guard, preserves live pauses and existing unspecified parameters, then updates only the requested stack.

```sh
python scripts/deploy.py --profile YOUR_PROFILE --account-id YOUR_ACCOUNT_ID --code-bucket YOUR_ARTIFACT_BUCKET --package artifacts/splitstats.zip --parameters artifacts/parameters.json --plan-only
python scripts/deploy.py --profile YOUR_PROFILE --account-id YOUR_ACCOUNT_ID --code-bucket YOUR_ARTIFACT_BUCKET --package artifacts/splitstats.zip --parameters artifacts/parameters.json
```

Plan-only performs read-only AWS checks, including guard status, and never uploads or changes resources. Deployment waits for stack completion and reconciles/checks the guard. Retained tables/buckets survive stack deletion; deleting the stack is not a data-erasure or zero-cost procedure. Check the outputs and confirm the alarm-email subscription.

## Connect clients and commands

After infrastructure verification, configure the allowed host/admin roles or IDs and set `StatisticsEnabled` true through another explicit deployment. Grant only intended community hosts write access. Complete real SGL sign-in to verify the identity-service and Discord membership integration.

In SGL, run `scripts/configure-statistics.ps1 -ApiUrl https://YOUR_API_ROOT`, then rebuild the Windows app. Its Hosting tab has Collect stats checked by default for each new lobby. A successful checked Open Lobby action arms collection; it waits for actual game/log authority. Uncheck to opt out before opening. The embedded endpoint is public configuration; no AWS/bot credential enters the app. The initial default endpoint is empty, so currently built unconfigured clients keep queued results local.

In SplitStatsWeb, configure `site-config.json` with the API root after verification. The default empty value keeps the tournament archive working and shows a clear disconnected state. Its normal GitHub Pages build publishes frontend-only `dist/`. The API CORS `FrontendOrigin` must match the website origin.

For optional AWS web hosting, set `EnableWebHosting` true. The backend stack then provisions a separate private web bucket, CloudFront origin access control, directory-index rewriting and a same-origin public GET API behavior. Build the frontend in SplitStatsWeb and run its explicit `scripts/deploy-s3.py` on this operator machine. That script reads the stack outputs, uploads only built web assets and writes the public CloudFront URL into the uploaded configuration. Private observations are never served through this bucket/distribution. The frontend owns its assets, while this repository owns infrastructure.

In SGL-Discord-Bot, deploy with `StatsApiFunctionArn` set to this stack's `StatsApiFunctionArn` output. Keep existing announcement configuration. Set the existing Discord application's single interaction URL to the statistics API's `/v1/stats/discord/interactions` endpoint. This avoids an extra Lambda hop on Discord's three-second acknowledgement deadline. The statistics gateway verifies signed PING requests without initializing data clients; authorized commands receive an ephemeral deferred acknowledgement after durable SQS enqueue. The worker runs the command and edits that private reply. The bot's optional forwarding endpoint remains compatible but is not the production callback. Register its guild-only `/stats` command with the bot repository's explicit operator script; assign command access to the configured stats-admin roles in Discord Integrations. Registration sends no channel messages and is not invoked by CI. Backend verification still enforces signatures, guild and roles independently of Discord UI visibility.

Use `/stats link`, `/stats alias-add`, `/stats alias-remove`, `/stats aliases`, `/stats unresolved`, `/stats resolve` and `/stats job`. New aliases backfill unambiguous history by default. Identity repair jobs use bounded batches/checkpoints and preserve the old public projection until the repair is ready. Bots remain excluded; ambiguous names require review.

## Initial mappings and tournament data

Bootstrap the admin-reviewed Discord/game-name mapping using link commands or authenticated `POST /v1/stats/admin/aliases` requests with stable idempotency IDs. Never infer identity from approximate spellings alone. The public frontend shows only linked player totals; unlinked observations remain private for later backfill.

The existing curated tournament can remain static independently. To prepare cloud observations from its approved artifact without uploads:

```sh
python imports/tournaments/import_tournament.py --data /path/to/SplitStatsWeb/data.js --event-id super-sweats-koth-2026-10-04 --title "Super Sweats KOTH" --date 2026-10-04T00:00:00Z --manifest imports/tournaments/super-sweats-koth-2026-10-04.json --output artifacts/tournament-observations.json
```

Review exact name aliases using `--aliases` when needed. The tool parses data, never executes the JavaScript. It prepares six log/medal observations plus four scoreboard observations for the reviewed source. Scores remain unknown for missing boards. Upload approved observations through admin-only `/v1/stats/admin/import` with an SGL admin bearer session and each observation ID as its idempotency key. Changed source data requires an increased `--revision`. Event totals stay separate from community totals; event-import receipt/collector ownership is bound to the submitting administrator.

## Budget operations and pilot

Use `scripts/budget-control.py --profile ... --account-id ... --action status` to inspect both sharing and statistics guards. The same script coordinates `pause` and acknowledged `resume`; a failed resume attempts to pause both again. Direct individual guard calls are for recovery, not the normal coordinated resume path. Resume requires `--acknowledge-budget-overrun`. Changing the amount or redeploying does not resume a latched pause.

The statistics guard subscribes to the existing 100% budget topic. It latches the pause, blocks public API routes and disables queue consumption. Five-minute reconciliation repairs drift; pending observations and local outboxes remain durable. A disabled service remains disabled on budget resume. Duplicate notifications cannot undo a completed operator resume. Storage, backups, monitoring, cached/static delivery and unrelated account services can still cost money; $30 is not a hard spending ceiling. The existing lobby-announcement service has its own disable control and is not silently claimed to be covered by this statistics/sharing guard.

Before community rollout, verify actual Windows process/file identity and encoding, log timestamp interpretation, collector authorization, an opted-out lobby, interrupted source handling, once-only retries, alias repair, eleven-match totals versus ten displayed matches, known bot exclusion and private-data boundaries. Test a real notification and controlled pause/resume, alarm delivery, DLQ recovery and backup restoration in an isolated environment. Local emulation does not establish live AWS/Discord permissions or the Windows game integration.

The pinned tournament manifest records the reviewed source hash/commit and exact event-only spelling aliases already present in the original builder. It reconciles truncated/OCR scoreboard spellings before participant IDs are assigned. It does not link Discord accounts or introduce fuzzy community matching. Review any mapping change and increase the import revision; mismatched source hashes are rejected.
