# Implementation status

The initial implementation includes versioned contracts, a log parser and SQLite outbox in SGL, authenticated intake, private persistence, precomputed public read models, alias administration, tournament conversion, dashboard integration and budget infrastructure. Local tests cover the synthetic pipeline. AWS deployment, real Discord command replies, the read API and budget cutoff controls have now been verified; real Windows match capture remains a pilot task. See [the deployment record](deployment-2026-11-28.md). See [the operator handoff](deployment.md). Historical alias backfill, bot-player exclusion and the Hosting collection workflow are confirmed. No product-policy questions remain open for the initial implementation; pilot/deployment inputs are listed below.

## Confirmed scope

- SGL owns collection and upload; SplitStatsWeb owns only the frontend; SplitStatsInfra owns backend, contracts, event import tooling and AWS infrastructure.
- The backend is maintained at `SGLifers/SplitStatsInfra`; the private `djcowchaser` repository is a staging snapshot.
- Use on-demand DynamoDB and lightweight Lambda with private S3 archives, starting with game-log observations.
- One host submits each match; retries and later source enrichment remain idempotent.
- Publish collected-history totals and leaderboards plus at most the latest ten community matches per player/gamemode. Keep historical contributions private for repairs.
- Preserve the existing six-match curated tournament under its own event scope, separate from community totals.
- Admins establish Discord/game-name mappings initially and maintain aliases through authorized commands.
- Adding an alias backfills matching, unambiguous retained history by default. Explicit effective-date limits remain available; collisions stay unresolved. Reindex affected totals, rankings and recent lists.
- Exclude identified bot players from public player statistics and leaderboards. Human players remain eligible in mixed matches; uncertainty is preserved rather than guessing bot/human identity from a name. This records "Exclude bots" as participant exclusion, not exclusion of every mixed match.
- Put a **Collect stats** option beside Open Lobby on SGL's Hosting tab, checked by default for a new lobby. The captured choice applies to that lobby session; it is not a one-time global opt-in or a separate manual stats-start workflow.
- Plan a $30/month account-wide budget, with a $10 statistics planning allowance within it. The $30 account budget and initial statistics deployment are now live; alerts are not a hard spending cap.

## Confirmed collection workflow

The host can uncheck Collect stats before opening a lobby. Capture the setting with the open request, retain it across retries of that same request, and keep it fixed for the open lobby. A checked successful Open Lobby action arms a collection session for that host/lobby; an unchecked action does not start collection for it. Reset the option to checked for a new lobby rather than silently persisting a previous lobby's opt-out as the new default.

Open Lobby still manages the Discord announcement; it does not establish that the game lobby exists or that a match has started. Collection must verify current game/log identity and SERVER authority and apply the normal match-lifecycle rules. Show waiting/collecting/upload status on Hosting. Successful Close Lobby, sign-out/account change or application shutdown ends new capture for that session; preserve legitimate queued observations for authorized retry. An interrupted active match remains incomplete, and a collection fault is reported independently of the Discord announcement.

The reviewed log fields cannot reliably distinguish every bot from every human or verify every custom ruleset. Preserve uncertainty and source coverage rather than silently promoting incomplete evidence.

## Inputs needed for the pilot and rollout

These values can be deployment/import configuration and need not block initial code:

- Target AWS account/profile, current deployed budget/guard state and a monitored alert recipient. Reuse the established `us-west-2` deployment conventions and existing sign-in service.
- Community guild ID, authorized host/admin role IDs or allowlists, and the existing Discord application configuration. Read existing deployment configuration before asking the operator to re-enter values. Bot/OAuth secrets belong in the existing secret setup path, never in chat or source.
- An admin-reviewed initial Discord-to-game-name mapping and representative sanitized Windows host logs for parser/timestamp/encoding validation. Synthetic fixtures can exercise the pipeline before the real-host pilot.
- Frontend hosting destination/custom domain, if any. Continue serving the existing tournament on GitHub Pages during development; a custom domain is not a coding prerequisite.

The existing SGL-Discord-Bot README describes REST announcement endpoints, membership/host-role checks, reuse of SGL sessions and separate Lambda infrastructure; it does not document an existing slash-command interactions router. Inspect that implementation before adding the command adapter, preserving the announcement contract and single Discord application routing. Its current sharing-budget cutoff does not pause bot resources; account-wide alerts and the exact coordinated pause coverage must be verified at rollout.

## Rollout sequence

1. Review the local implementation and synthetic tests.
2. Supply deployment configuration and approved initial identity mappings on the operator machine.
3. Deploy disabled infrastructure while preserving budget pauses, then verify alarms, authorization and command routing.
4. Pilot representative sanitized Windows logs and controlled retries/repairs before enabling community collection.
5. Connect independently released clients and import approved tournament observations if desired.

Keep releases independent. Repository links now target SGLifers. Any future GitHub OIDC deployment identity must explicitly trust the permanent repository; no cloud deployment permissions are changed by copying the Git history. AWS resource names should use stable service/environment identifiers rather than the GitHub owner, so the transfer does not recreate data stores.
