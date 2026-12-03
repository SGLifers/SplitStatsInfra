# Statistics implementation handoff

Updated 2026-11-29. The user authorized bringing the four private djcowchaser staging repositories into the equivalent permanent SGLifers repositories, with accidental Jeremiah Brandt / jeremiahjbrandt commit identities corrected to Codex.

## Latest authorization and deployment

Arena deployment completed after the source credentials were refreshed successfully. Backend `72a3508` is live in the existing us-west-2 stack: UPDATE_COMPLETE, all four active Lambda functions match the verified package hash, the public metrics API responds, and the prior unpaused budget state was preserved. All SGL workflows for `1be342c` also passed. At the operator's explicit request, SGL process 15744 and Splitgate process 59296 were left running; the client-side projection fix has not been activated in that running app. The existing preview shortcut now targets `artifacts/arena-native-counters/app/SGL.exe` with `--no-update` for the next launch. Only SGL needs restarting, followed by Resume collection; no game restart or collector reinstall is needed. Historical observations were not modified or replayed. The earlier pending-deployment paragraph below records the resolved credential failure.

Arena counter follow-up: backend `72a3508` and SGL `1be342c` preserve Arena Royale's additional native Biome context, which the original strict projection rejected. Both Inferno/North and Fracture/West captures passed offline C# → schema → service checks, recovering five and six human counter rows respectively without uploading or changing production observations. All 146 backend tests and 160 C# statistics checks passed. The fixed SGL preview is under `artifacts/arena-native-counters/app`. The operator explicitly asked to deploy the service fix while leaving the running SGL and Splitgate open during the last match; do not restart either app. Deployment is still pending: refreshed credentials continued returning ExpiredToken while assuming the target role from source profile `976677006131_AdministratorAccess`. A specific source-profile refresh was requested. The deploy script failed before any production mutation. Gun Game kills verification is separately deferred on local SGL branch `codex/gun-game-kills-pilot` (`9c10089`); its local-only collector pilot was built but not installed or merged.

Rollout follow-up: after the operator confirmed both apps closed, collector `0.6.0-native-counters` was installed through the normal installer with a backup. All ten receipt files matched their hashes, the nine bundled Lua sources matched exactly, and the collector flag was enabled. The `0.6.7-preview` executable was launched from its own folder with `--no-update`; its window was responding. The existing preview shortcut points to this build. GitHub's full Windows build/check workflow and statistics workflow for `ce0d8c8` both passed. The operator must reopen Splitgate and complete a new collected match for live cloud validation; no old observations were replayed.

The operator authorized integration of seven verified native counters on 2026-12-02. See [native counters](native-counters.md) for the strict named-context contract, missing-versus-zero behavior, source replacement rules and rollout checks. Backend `6528808` is deployed to the existing us-west-2 stack, with all four Lambda package hashes verified and the previous unpaused budget state preserved. Frontend `9ce34e3` passed Pages deployment; the published catalog contains all seven fields. Validation passed 145 backend tests, 65 frontend tests, five archive tests, 157 C# statistics checks, 26 Lua/transport tests, the core/history suite and a synthetic C# → JSON Schema → service check. No historical observations were replayed or reindexed. SGL source is pushed through `ce0d8c8`; a `0.6.7-preview` executable is built under its ignored `artifacts/native-statistics-integration/app` directory. Installing collector `0.6.0-native-counters` requires closing Splitgate and restarting it afterward. At this note's writing, the operator was asked to close the game and SGL; do not replace running files without that confirmation. This is not a stable desktop release, and fresh automatic live-match validation remains pending. This implementation also accepts the exact observed native timed team tie as a validated draw.

Royale Wins is implemented and deployed at the user's request. Backend `d1f6bde` derives `royale.wins` from one final authoritative Hangman winner and actual native game team IDs; no display-order, name, XP or placement-medal inference is used. Frontend `0d4bdfe` exposes P2P Royale wins, profile totals and per-match columns, retaining the separate pre-P2P archive. All 140 backend and 64 frontend tests, CloudFormation lint, frontend build and Pages deployment passed. The standard us-west-2 deployment preserved previous parameters and the unpaused budget state. Five retained matches were reindexed, adding known results for 39 human rows; original observations, every other numeric total and player identities were verified unchanged. One older Arena match lacks team IDs and remains unknown. A subsequent live match automatically published Royale wins through the deployed service. The private audit is under `artifacts/royale-wins-20261129`. No new SGL executable, collector change, hook or manual gameplay test was required for this metric; SGL 0.6.6 was already published separately for the first-install output-folder repair.

The user authorized integrating the 2026-11-29 memory-label pilots. The backend accepts optional native `modeName` and ID-validated `customMap`, exposes display names in summaries/mode filters, preserves the native FFA interpretation for named modes, and labels KOTH Hill Time in seconds. Team winners and points still use the existing log outcomes joined to captured numeric team IDs. Extended variants and rule overrides are explicitly out of scope. No historical manual captures or guessed team mappings were uploaded. See [native scoreboards](native-scoreboards.md). Validation passed 136 backend tests, CloudFormation lint, the C#-to-Python JSON contract/service check and live Lambda-package hash/unit checks. The deployment preserved all previous stack parameters and budget state. SGL has a locally installed 0.4.0-memory-labels collector with normal installer backups, and a 0.6.5 preview under `artifacts/memory-metadata-preview/app`. A fresh automatic match after game relaunch remains the next live validation; this is not a stable desktop release.

The user requested Discord identity links for the manual P2P ranked snapshot. A reviewed operator update registered/reused 39 identities for 73 ranked rows and published their existing profile projections, with unchanged numeric totals and game-name aliases. Kr33d/wgrid93 were explicitly confirmed; the older Kr33d row and Ace 1/Persius/Walkn Weapn stay unlinked. See [ranked identities](ranked-identities.md). Frontend source is pushed as 5ff4f61; no backend runtime deployment was needed.

The user authorized the new UTC Matches table, finish reasons, scores and winners, plus tournament-style expandable team scoreboards without a Medals column. See [match results](match-results.md). The backend is deployed with 125 passing tests. All 45 retained community matches were refreshed, followed by seven bounded outcome refinements; numeric totals, player profiles and aliases stayed unchanged. Web commits through fe8a676 are published and verified on desktop/mobile. The SGL team-ID preview/source is built and pushed through 01057b1. Historical team winners remain unknown when no actual game-team-ID mapping was captured. No in-progress recovery was added; a stable desktop release remains separate.


The initial post-shutdown season is now displayed as **P2P**. Its `initial` identity, existing season intervals, observations and projections are unchanged; the rename is applied when season metadata is read, including previously persisted Initial season records. The backend update is deployed with existing roles/budget state preserved and 116 passing local tests. The redesigned web Leaderboards page keeps the user's pre-P2P top-100 CSV archive separate from these community results; the archive does not enter cloud match or identity storage.

Team names and Multi-team Domination are implemented and verified against the automatic Erosion capture; see [scoreboard teams](scoreboard-teams.md). The service is deployed, and the dashboard team column is published through its existing Pages workflow. The separate SGL team preview is built; the running desktop/game were left open. The one already-collected pilot was queued under its existing identity; no recovery or stable desktop release was added.

Arena Royale support is verified end to end in SGL's local 0.6.5 preview (`a1674b9`), deployed backend `23f5b08` and published frontend `7db6209`; see [Arena Royale](arena-royale.md). The automatic Outskirts pilot published both observations, displayed exactly 14 human rows from a 20-row/six-bot snapshot, and increased the host's match count exactly once (21 to 22) with matching combat/XP totals. The Lua reader is installed locally with backups. The user stopped Computer Use because they are actively playing and launched/resumed SGL themselves; do not control their game or desktop while they play. The restored lobby leaves stats paused until Resume collection. The user explicitly declined in-progress-match recovery; keep collection limited to subsequent matches. Historical manual snapshots have not been uploaded. Stable desktop release publication is still separate.

Latest follow-up: public Unlinked labels were removed at the user's request; link status remains in the authenticated Admin view. Frontend `70682d5` versions the changed assets to avoid cached old modules against new HTML. Backend `7a63117` adds per-match reviewed map labels and corrected the host-confirmed Forest of Fades Gun Game without changing player rows. See [custom map investigation](custom-map-names.md). Automatic custom title extraction is not yet implemented: prior UE4SS diagnostics verify `GameState.MapData` and `MapContentDefinition`, but their live custom title fields still need inspection. The running game has not been modified.

The user authorized unlinked human statistics in all public views, marked Unlinked. Backend `bf922c8` and frontend `2a5b0ea` are live. Twenty retained matches were reindexed without changing existing linked totals; a subsequent real match automatically populated new provisional profiles. See [unlinked players](unlinked-players.md) for namespace/collision rules, alias replacement, validation and rollout evidence. Discord identity resolution remains admin-reviewed; game-name totals do not prove a person's identity. No desktop release is needed.

The user also authorized native postgame scoreboard integration and an initial season containing all collected community matches. The service and season dashboard are live; see [the native scoreboard rollout](deployment-native-scoreboards.md) for current implementation, live TDM pilot, retry fix and validation limits. Earlier log-only notes below describe historical stages rather than current feature scope.

The user subsequently authorized deployment on 2026-11-28. The production stats service, existing sharing-budget update and bot integration are deployed in us-west-2. The public dashboard is connected. Discord validated the signed direct callback, and the user confirmed a real `/stats aliases` command returned a private response. See [the deployment record](deployment-2026-11-28.md) for current state. A desktop 0.6.2 release connects the production endpoint; verify its release status through GitHub rather than inferring it from a local build.

The repository-delivery restrictions below describe the earlier source migration, not a prohibition on this later authorized deployment. No real game observations or identity aliases were fabricated for validation. A Windows match-capture pilot and reviewed member mappings remain rollout tasks.

## Permanent repository delivery

The permanent repositories are:

- [SGLifers/SplitStatsInfra](https://github.com/SGLifers/SplitStatsInfra): private backend, contracts, imports and infrastructure.
- [SGLifers/SGL](https://github.com/SGLifers/SGL): public Windows collector and app.
- [SGLifers/SGL-Discord-Bot](https://github.com/SGLifers/SGL-Discord-Bot): public signed statistics-command adapter and announcements.
- [SGLifers/SplitStatsWeb](https://github.com/SGLifers/SplitStatsWeb): public frontend and preserved tournament archive.

The three existing upstream repositories matched the staging prerequisites exactly. Imported implementation trees were verified byte-for-byte against staging before follow-up repository-link and Windows test-harness fixes. Nine incoming commits had their author and committer identities corrected to `Codex <codex@openai.com>`, preserving their original timestamps, messages and code trees. Existing published upstream commits remain unchanged. The first four backend commits were already attributed to Codex and retain their original hashes. No force push is required. The private staging repositories remain unchanged historical snapshots.

The earlier repository delivery transferred source and ran existing validation/site workflows. At that point it had not deployed AWS, registered Discord commands, changed live budgets or published a desktop release. The subsequent authorized deployment is recorded above. The later deployment populated both production statistics endpoint configurations. Future instructions determine deployment and release authorization.

## Corrected history and recovery

[The commit map](../handoff/statistics-v1/commit-map.json) records original staging hashes, corrected implementation hashes and unchanged upstream prerequisites. [The recovery manifest](../handoff/statistics-v1/manifest.json) records corrected branch heads and bundle checksums. Current bundles have been regenerated from the corrected history and include permanent-repository link updates; the frontend bundle also includes the Windows CRLF test-harness fix. Do not use old staging hashes when referring to the corrected permanent commits.

For normal continuation, fetch the permanent repository's main branch and inspect local changes before switching. Git bundles remain an optional fallback: fetch the corresponding bundle into a clone containing its prerequisite, after checking its SHA-256 and running `git bundle verify`. Never force-push an existing main branch or replace newer user work.

## Validation for the transfer

Local checks passed for the 54 backend tests, 52 bot tests, 43 sharing tests and 27 statistics collector assertions. The desktop built without warnings/errors and isolated Hosting checks passed. Dashboard tests initially exposed an LF-only import-removal regex on Windows; accepting CRLF fixed the harness and all eight tests/build passed. Backend ARM64 packaging and CloudFormation lint passed. Deployment scripts are checked with mocked AWS only. Existing CI repeats the runtime-specific checks, including Python 3.13 and Windows WPF coverage.

The earlier implementation and staging validation below remains historical evidence; it is not a live AWS/Discord pilot. See [deployment.md](deployment.md) for the distinct operator rollout.

## Live identity administration follow-up (2026-11-28)

Full Steam names now derive their first-20-character log lookup. Private observed-name and member-directory APIs support previewed idempotent bulk jobs. The live admin page is https://sglifers.github.io/SplitStatsWeb/admin.html and uses Discord PKCE login for reviewed linking. Current deployed backend code is `f7fcafe` (75 tests); frontend code is `3d704ef` (12 tests/build); bot command guidance is `57124de`. All CI passed and the signed-in browser page was verified. Real observations arrived and the user's original-name registration backfilled existing retained matches without reupload or duplicate totals. See the deployment record for details. Earlier validation counts and rollout descriptions below are historical; no AWS credential refresh or desktop release is pending for this follow-up.

## Live map and mode correction follow-up (2026-11-28)

Backend `ea16fb1` normalizes map names in public summaries and classifies explicit log evidence, frontend `319af98` displays readable maps/modes, and collector `e686700` is published as SGL 0.6.3. Seven existing observations received source-verified metadata revisions; a newly arrived Takedown classified automatically. Generic Deathmatch variants remain explicitly unspecified. The live browser history and signed updater download were verified. All checks passed (80 backend tests, 13 frontend tests, 31 collector assertions and Windows release checks). See the deployment record; no further deployment or release is pending for this follow-up.

## Implemented behavior and agreed product decisions

- SGL is the collector. Hosting offers **Collect stats**, checked by default for each new lobby. Capture that choice with the Open Lobby request and preserve it through retries. A successful checked announcement arms collection; actual process/log identity and SERVER evidence still control capture. Open/Close Lobby manage Discord announcements rather than the game itself.
- Incremental UTF-8 log parsing captures rounds, outcomes, raw scores, medals and observed names. SQLite atomically checkpoints parser state/partial bytes and immutable outbox entries. Collector storage/identity is bound to the signed-in account. Retries use the exact observation bytes and idempotency ID, and receipt polling distinguishes accepted from published. Close, sign-out/account change and shutdown stop new capture.
- Raw scores do not establish named kills, damage, deaths or XP. Deathmatch experience names alone do not establish the precise variant. Unverified log timestamps remain explicit; public recent ordering falls back to receipt time.
- Scoreboard capture/OCR and game-memory extraction are deferred. The contract and metric registry support later enrichment using the same match/participant IDs. Revisions replace prior contributions; contradictions remain unknown.
- One host submits each match. AWS uses on-demand DynamoDB, private S3, SQS and Lambda. Intake is authenticated through the existing SGL identity service and Discord membership/host policy. Private observations and contributions support repairs; public APIs expose precomputed totals/rankings and only the latest **ten** player/gamemode matches. There is no arbitrary historical match or raw archive URL API.
- Bots are excluded from public player totals and rankings; human players in mixed matches remain eligible. Uncertain names/bot identity are not guessed. Admin-reviewed aliases can establish human identity, but identified bots remain excluded.
- Admins initially link Discord IDs and exact game names. New aliases backfill unambiguous matching history by default. NFC/casefold matching, effective intervals, collision checks and explicit participant resolution avoid fuzzy automatic identity merges. Alias repairs are checkpointed in batches and retain the previous public projection until ready.
- SplitStatsWeb remains frontend-only. It implements mode/metric rankings with a top-player chart, player search, totals and latest-ten views. Missing values differ from numeric zero. The existing six-match Super Sweats KOTH archive is retained separately, with its original data and videos.
- The cloud tournament importer is event-scoped and data-only. A pinned manifest records the original artifact hash/commit and exact aliases already used by the original builder. It reconciles OCR/truncated spellings before assigning participant IDs. These mappings never become fuzzy community rules or Discord links. Do not add medal-event rows and medal aggregates together.
- The existing SGL sharing stack remains the single account-budget owner. Its source default is now **$30/month**, with actual-cost alerts above $15/$24/$30. Statistics has an estimated $3–7 monthly cost and $10 planning allowance within the $30 account budget. These are estimates and budget alerts, not a hard cap. The statistics guard subscribes to the sharing cutoff topic and blocks the API/stops queue consumption; coordinated acknowledged resume preserves data and existing pauses. Nothing changed in the live account.

## Where the code is

**SplitStatsInfra:** `backend/splitstats/model.py` validates/consolidates observations; `service.py` owns durable intake, contributions, aliases/jobs and public projections; `store.py` has memory/AWS storage and fenced guild leases; `api.py` owns HTTP and signed Discord command routing; `http.py` verifies SGL identity and Discord membership. `backend/handler.py` wires API/SQS/reconciliation. `backend/budget_guard.py` implements the statistics pause. Contracts are in `contracts/`, CloudFormation in `infra/template.json`, local-only packaging/operator scripts in `scripts/`, and tournament conversion/manifests in `imports/tournaments/`.

**SGL:** `src/SGL.Core/StatisticsLog.cs`, `StatisticsJournal.cs` and `StatisticsCollection.cs`; Hosting integration in `src/SGL.Desktop/MainWindow.Hosting.cs`, `MainWindow.Statistics.cs` and XAML; portable tests in `tests/SGL.Statistics.Tests`; Windows Hosting checks in `tests/SGL.Desktop.HostingChecks`. The sharing budget default changes are in `sharing/infra/`. `scripts/configure-statistics.ps1` embeds only a verified public API URL.

**SplitStatsWeb:** `assets/stats.js`, `model.js`, `stats.css` and root `index.html`; `site-config.json`; Node/DOM tests under `tests/`; frontend-only build under `scripts/build.mjs`; original event under `tournaments/super-sweats-koth-2026-10-04/`. The original root `data.js` is retained. The build excludes private/raw/tooling files. Existing main-triggered Pages automation is preserved.

**SGL-Discord-Bot:** `backend/stats_adapter.py` forwards original signed interaction bytes; `backend/handler.py` adds the optional route; `infra/` includes scoped invocation wiring and packaging; `scripts/register-stats-commands.py` upserts only the guild `/stats` command. The backend verifies signatures/guild/admin policy and owns identity state. Commands are link, alias-add, alias-remove, aliases, unresolved, resolve and job. No real Discord commands were registered or messages sent.

## Validation already completed

- Backend: **54** tests, including MemoryStore and Moto DynamoDB/S3, authentication/signed interactions, revisions, bots, interval/collision/backfill/manual repair, interrupted indexing, latest-ten limits, budget controls and mocked deployment preservation. CloudFormation lint passed and ARM64 Python 3.13 packaging succeeded; native ELF architecture was checked.
- Backend CI passed on both implementation commits, most recently [run 45892729938](https://github.com/djcowchaser/SplitStatsInfra/actions/runs/45892729938).
- SGL: **27** portable parser/journal/mock-upload assertions passed. Windows desktop and Hosting-check projects cross-compiled on Linux without warnings. After staging delivery, Windows CI also passed the desktop build, all 27 collector checks, core/history, all audited gamemode controls, Mods UI, Hosting UI, the pinned UE4SS smoke check and unsigned packaging. **43** existing sharing tests, mocked PowerShell deployment/control tests and sharing CloudFormation lint passed.
- Discord bot: **52** Python tests, mocked PowerShell deployment tests (including preservation of the optional stats integration), and CloudFormation lint passed.
- Frontend: **8** Node/DOM tests and static build passed. Tests include an actual synthetic C# parser -> backend public-response fixture, unknown versus zero, safe text rendering and byte-identical tournament data. Production dependency audit reported zero findings. Browser visual QA was unavailable because the Sites preview relay failed; do not claim visual/browser verification.
- Actual approved tournament artifact passed an isolated in-memory integration: 10 observations (6 log + 4 scoreboard), 16 distinct players, 48 match participations and 32 scoreboard-covered participations. No upload occurred.
- Bundles were verified in matching repositories. Earlier patch exports were also checked against clean upstream base worktrees.

Useful commands (run in the matching repository):

```sh
# SplitStatsInfra: use Python 3.13 and an isolated environment
pip install -r requirements-dev.txt
PYTHONPATH=backend python -m unittest discover -s tests -v
cfn-lint -r us-west-2 -t infra/template.json
python scripts/package.py --output artifacts/splitstats.zip

# SGL: .NET 10; live WPF execution requires Windows
dotnet run --project tests/SGL.Statistics.Tests -c Release
dotnet build tests/SGL.Desktop.HostingChecks -c Release -p:EnableWindowsTargeting=true

# SplitStatsWeb: Node 24
npm ci
npm test
npm run build

# SGL-Discord-Bot: install its own requirements and use backend on the import path
PYTHONPATH=backend python -m unittest discover -s tests -v
cfn-lint -r us-west-2 -t infra/template.yaml
```

On the original workspace, tools were installed under `/workspace/scratch/dotnet/dotnet`, `/workspace/scratch/stats-venv/bin/python` and `/workspace/scratch/pwsh/pwsh`. These paths may not survive a new environment; use available tools or install documented dependencies. Do not assume workspace artifacts or chat attachments are durable; use the committed bundles instead.

## Historical staging CI and hosting (2026-11-26)

The new private copies retain the existing workflows. Dashboard validation, Discord service validation, SGL sharing validation and the Linux statistics collector workflow passed after the initial staging push. After the SQLite fixture-cleanup follow-up, [Windows CI](https://github.com/djcowchaser/SGL/actions/runs/45895069578) passed every test step and unsigned packaging. This verifies automated Windows/WPF checks; it does not verify capture from a running game or live AWS/Discord behavior.

The setup-guide Pages workflow failed because the new SGL repository has no configured Pages site (HTTP 404). SplitStatsWeb's Pages workflow passed its frontend checks/build, then failed when attempting to create a site with the integration (HTTP 403). These are staging hosting configuration issues. Neither failure is an AWS deployment or proof of a code/test failure. Do not enable public Pages hosting for the private copies merely to clear these checks; the user requested private staging at that time. The later permanent-repository delivery preserves the existing SGLifers hosting workflows.

## Later rollout work, separate from repository delivery

[docs/deployment.md](deployment.md) is the operator guide. Deploy on the user's credentialed machine, initially disabled and preserving any live sharing/statistics budget pause. Supply the actual account/profile, guild, host/admin policy, bot-secret reference/public key, monitored email, cutoff topic and frontend origin. Bootstrap reviewed player mappings, wire/register signed commands, then configure client API URLs. Both SGL and SplitStatsWeb currently have empty statistics URLs, so they do not contact an undeployed backend.

Pilot on Windows with representative sanitized host logs: process/file identity, actual encoding/log grammar, timestamps, opt-out, interrupted capture, retries and authorization. Verify live AWS IAM, alarm/notification delivery, controlled budget pause/resume, DLQ handling and backup restoration, and complete browser visual/accessibility checks. These were not established by local tests or cross-compilation. No additional feature coding is currently planned for the initial log-first scope, but pilot findings may require fixes. Scoreboard/memory extraction remains a future feature.

The original source review used SplitgateHost commit `29a2ae2c2ffd1cecb291dad8824cd536b45ae024`. SplitStats and SplitStatsScoreboardReader were unavailable, and the user accepted SplitgateHost as sufficient evidence. Backend architecture/source/cost documentation here is authoritative; the copies under SGL record the original planning session. No secrets, private game logs or real AWS credentials should be added to the handoff.
# Multi-team Hotzone follow-up (2026-11-28)

Multi-team Hotzone support is implemented and deployed, with a verified three-team automatic capture and public match enrichment. See [the validation and operator notes](multiteam-hotzone.md). SGL's separate Hotzone preview enables future native uploads; its running Arena preview was left untouched. No in-progress recovery or stable desktop release was added.

