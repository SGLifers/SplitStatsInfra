# Implementation readiness

The architecture is ready for implementation of the contracts, log parser, local outbox, authenticated intake, private persistence and materialized public read models. Three product-policy choices remain pending confirmation; none requires redesigning the persistence model. Keep policy configurable and avoid hardcoding the proposed choices as established decisions.

## Confirmed scope

- SGL owns collection and upload; SplitStatsWeb owns only the frontend; SplitStatsInfra owns backend, contracts, event import tooling and AWS infrastructure.
- The backend is initially hosted at `djcowchaser/SplitStatsInfra`, with an organization transfer planned later.
- Use on-demand DynamoDB and lightweight Lambda with private S3 archives, starting with game-log observations.
- One host submits each match; retries and later source enrichment remain idempotent.
- Publish collected-history totals and leaderboards plus at most the latest ten community matches per player/gamemode. Keep historical contributions private for repairs.
- Preserve the existing six-match curated tournament under its own event scope, separate from community totals.
- Admins establish Discord/game-name mappings initially and maintain aliases through authorized commands.
- Plan a $30/month account-wide budget, with a $10 statistics planning allowance within it. No live budget changes or deployments have occurred.

## Product choices awaiting confirmation

| Choice | Proposed behavior | Implementation consequence |
| --- | --- | --- |
| Alias backfill default | Adding an alias attaches unambiguous retained historical observations by default, with explicit date limits available | Identity resolution and affected old/new player totals/recent lists are reindexed; collisions stay unresolved |
| Bot-enabled matches | Include eligible human-player statistics and exclude identified bot rows; disclose unresolved identity/bot coverage | Eligibility policy operates per participant; excluding whole bot-enabled matches is an alternative |
| Collection workflow | Host enables collection once; SGL then collects/uploads automatically while hosting and authorized | Persist a per-user preference, check SERVER authority, and visibly show collection/upload state; manual session controls are the alternative |

The reviewed log fields cannot reliably distinguish every bot from every human or verify every custom ruleset. Preserve uncertainty and source coverage in either policy rather than silently promoting incomplete evidence.

## Inputs needed for the pilot and rollout

These values can be deployment/import configuration and need not block initial code:

- Target AWS account/profile, current deployed budget/guard state and a monitored alert recipient. Reuse the established `us-west-2` deployment conventions and existing sign-in service.
- Community guild ID, authorized host/admin role IDs or allowlists, and the existing Discord application configuration. Read existing deployment configuration before asking the operator to re-enter values. Bot/OAuth secrets belong in the existing secret setup path, never in chat or source.
- An admin-reviewed initial Discord-to-game-name mapping and representative sanitized Windows host logs for parser/timestamp/encoding validation. Synthetic fixtures can exercise the pipeline before the real-host pilot.
- Frontend hosting destination/custom domain, if any. Continue serving the existing tournament on GitHub Pages during development; a custom domain is not a coding prerequisite.

The existing SGL-Discord-Bot README describes REST announcement endpoints, membership/host-role checks, reuse of SGL sessions and separate Lambda infrastructure; it does not document an existing slash-command interactions router. Inspect that implementation before adding the command adapter, preserving the announcement contract and single Discord application routing. Its current sharing-budget cutoff does not pause bot resources; account-wide alerts and the exact coordinated pause coverage must be verified at rollout.

## Implementation sequence

1. Finalize versioned observation/read contracts and synthetic fixtures, including stable match identity, provenance and distinct missing-value states.
2. Implement the SGL parser/checkpoint/outbox and backend validation/idempotent intake against those contracts.
3. Implement DynamoDB contributions, version-aware indexing and bounded public projections, with rare full affected-scope repair jobs.
4. Add identity administration and approved tournament import, then integrate the SplitStatsWeb API client and views.
5. Prepare infrastructure and budget-control changes, run isolated integration/pilot checks, and deploy through the explicit operator workflow.

Keep releases independent. During the later GitHub organization transfer, update repository links, CI permissions and any GitHub OIDC subject restrictions. AWS resource names should use stable service/environment identifiers rather than the GitHub owner, so the transfer does not recreate data stores.
