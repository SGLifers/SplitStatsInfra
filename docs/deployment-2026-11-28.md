# Production statistics deployment — 2026-11-28

- AWS account: `633398616560`; region: `us-west-2`; named operator profile: `633398616560_OrganizationAccountAccessRole`.
- Statistics stack: `splitstats`, enabled and unpaused.
- Public API: https://beswxfaze3.execute-api.us-west-2.amazonaws.com
- Dashboard: https://sglifers.github.io/SplitStatsWeb/
- Discord guild: `1532233096571650159`; application: `1574270195906642051`.
- Direct signed interaction callback: `https://beswxfaze3.execute-api.us-west-2.amazonaws.com/v1/stats/discord/interactions`.
- Guild-only `/stats` command: `1576334232375001240`.

## Authorization

The existing Admin, Moderator and Events Organizer roles can submit observations. Alias administration is restricted to the server's actual Administrator role (`1532239154623156396`) and guild owner. Existing lobby announcements remain enabled in their original channel. No credentials are embedded in desktop or browser configuration.

The callback verifies Discord signatures, guild and administrator policy before queueing. Signed PING is handled without constructing data-service clients. Commands are durably enqueued and acknowledged with an ephemeral deferred response; the worker edits that original private reply. The direct callback avoids an extra Lambda hop and its cold-start delay. Callback tokens remain in encrypted private queue messages, are never logged, and expire without public exposure. Command mutations retain the Discord interaction ID for idempotency. The API function uses 1024 MB to keep the acknowledgement path responsive; workers remain 256 MB.

## Verified controls and checks

- All four deployed Lambda packages match the locally built Python 3.13 ARM64 ZIP.
- Public API health, metric/mode/player/tournament routes and the exact GitHub Pages CORS origin work.
- An actual SGL Discord session passed live membership and administrator checks without writing aliases or match data.
- The user confirmed a real `/stats aliases` command returned its private response.
- The shared account-wide budget is now $30/month, with existing actual-cost alert thresholds above $15/$24/$30. The stats guard subscribes to its cutoff SNS topic; it does not create another budget.
- A controlled stats-only pause blocked public API access with HTTP 403 and disabled queue consumption. Resume restored the prior disabled state without pausing sharing. Collection was enabled after verification.
- The user confirmed the operational alarm email subscription. All four statistics alarms were OK, with processing and failure queues empty after the read-only Discord test.
- Backend tests: 62. Bot tests: 52. Dashboard tests: 8. Desktop build, 27 collector checks and isolated Hosting checks passed. GitHub CI repeats platform-specific verification.
- The GitHub Pages dashboard and original tournament archive both return HTTP 200. AWS web hosting remains disabled, so no additional CloudFront distribution was provisioned.

The first provisioning attempt exposed a missing API name. The template was corrected, the empty rolled-back stack was removed after checking retained resources, and the successful stack was recreated. Existing sharing/bot data was preserved.

## Original-name linkage and bulk administration follow-up

The subsequent Windows pilot delivered real SERVER observations. Original Steam names now register both their complete spelling and their first 20 Unicode characters, with normalization and ownership-collision checks. Reapplying a legacy alias upgrades its derived lookup; historical backfill deduplicates matching observations. The user's reviewed original-name link successfully backfilled four retained match entries and 47 medal events. The temporary explicit log-name repair was retired after confirming the original name alone supplied the derived lookup. No observations were rewritten or uploaded again. The reported Takedown match arrived, but its log evidence does not establish the exact mode; its unknown classification is retained.

The [player-link administration page](https://sglifers.github.io/SplitStatsWeb/admin.html) is live. It shows observed unlinked names beside a searchable Discord member directory, accepts full Steam names, previews up to 25 links, and saves through idempotent asynchronous jobs. Known bots are excluded and no member assignments are guessed. Private review and writes require the current server Admin role or guild owner. Browser login uses PKCE through the existing SGL identity service; bearer credentials remain in page memory. Server Members intent is enabled for directory lookup. The guild `/stats` command was re-registered with original-name guidance.

Backend commit `f7fcafe` is deployed; the active Lambda package matches the final local ZIP and the stack is UPDATE_COMPLETE, enabled and unpaused. Successful HTTP 204 preflight responses were verified from the exact Pages origin. Live checks covered private-route denial without authentication, member search, original-name preview, bulk save and retry using the same job, completed backfill, and absence of duplicate recent matches. The user completed Discord login and the authenticated browser page displayed their linked log name and member search result. Backend tests (75), frontend tests (12), frontend build and backend/frontend/bot CI passed. No desktop release is needed for these service and website changes.

## Remaining rollout work

Admins must establish reviewed Discord/game-name aliases, for example `/stats link` with a selected member and exact observed game name. No bulk mapping was guessed or imported. Existing tournament data remains available as a separate static archive; it was not silently imported into community totals.

A host should pilot capture from an actual Windows match using SGL 0.6.2, with Collect stats checked before Open Lobby. Verify outcomes, process/log identity, opt-out, interrupted capture and publication receipts before broader rollout. This deployment did not fabricate game results or collect a match merely to populate the dashboard. Log-derived outcomes/raw scores/medals are supported; named combat counters still require future scoreboard/memory collection. Operational alarm confirmation and pause tests do not constitute a billing-generated notification, DLQ recovery or backup-restore drill.

Budget controls reduce activity after delayed AWS billing notifications; storage, backups, logs and unrelated services can still accrue costs. The budget is not an exact account spending ceiling. Use the documented coordinated budget-control script for future pause/resume operations.
