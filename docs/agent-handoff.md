# Statistics implementation handoff

Updated 2026-11-26. This document is self-contained; the next agent should not need the prior chat. Start here before continuing delivery. All four private djcowchaser repositories are now pushed to main. The Git bundles linked below remain a verified fallback for recovery.

## Current task and authorization

The user requested implementation of log-first stat collection, cloud persistence and public visualization, with local testing. The latest delivery request is to **create private repositories under `djcowchaser` and push the three remaining implementations there**. The user will move them into the actual SGLifers repositories later. This replaces the earlier plan to push directly to SGLifers main or open PRs there.

The user also explicitly requested these handoff notes for a new agent session. Do not restart implementation or assume the commits have been lost. Do not deploy AWS or request AWS credentials for this handoff: the user will deploy from a different machine later. Infrastructure code includes the budget changes, but no live AWS resources or budgets were changed. Future user instructions determine any later deployment authorization.

## Delivery status — completed

On 2026-11-26 the user created the three empty private staging repositories. Their privacy and empty refs were verified, and all three tested implementation commits were pushed to `main` without force. Remote commit IDs and private visibility were verified after the push. The delivery blocker is resolved for the requested private copies.

| Original source | Delivered private staging repository (`main`) | Tested implementation commit |
| --- | --- | --- |
| `SGLifers/SGL` | [djcowchaser/SGL](https://github.com/djcowchaser/SGL) | `6cda009480c446ae4b0d410cbe48b5ec730d5749` |
| `SGLifers/SplitStatsWeb` | [djcowchaser/SplitStatsWeb](https://github.com/djcowchaser/SplitStatsWeb) | `9cbb662e3455dff2bae53c7a35eca122ecabd66c` |
| `SGLifers/SGL-Discord-Bot` | [djcowchaser/SGL-Discord-Bot](https://github.com/djcowchaser/SGL-Discord-Bot) | `cd3b6bb86e1643092eb067ff0ce0ff0d0303b8fc` |

`djcowchaser/SplitStatsInfra` is also private and pushed to main. Its backend implementation is `4eaafcbad69913309d4cdce2cb5ada16366005ee`, tournament manifest follow-up is `96a95c5541f04ce96c00d1c3bd07abec15824770`, and initial recovery/handoff is `e5e3f60fce8a31b23f8cf24275e3db9e45fbd6de`. Later commits update this delivery record. SGL includes a follow-up to original implementation `a381cee31b97e68b8abe84ad695ac5222ffb216e`: Windows CI passed all 27 collector assertions but found a test-fixture cleanup lock; `6cda009` clears SQLite pools before deleting the isolated fixture. These repositories retain the original upstream history. The surviving workspace checkouts keep their original SGLifers `origin` and add the private copy as `staging`; local implementation branches remain `feat/statistics-v1`.

The user's next step is to move the changes to the actual SGLifers repositories later. Do not create PRs, merge into SGLifers, transfer repositories or deploy AWS without subsequent task instructions. New sessions can clone the private repositories directly; rebuilding from the bundles is optional.

Historical access issue: SGLifers pushes, fork creation and branch creation returned HTTP 403. Both GraphQL and REST private-repository creation were also rejected by the integration. The user resolved the immediate delivery task by creating the private staging repositories manually; the integration can push to them. This does not establish that organization write or repository-creation access has been fixed. Keep this distinction when attempting future transfers/PRs.

## When the user later moves the changes upstream

The SGLifers repositories already exist, so moving this work normally means fetching the staging history into a clone of the matching upstream and reviewing/merging the implementation commits. Do not assume GitHub repository transfer can replace an existing destination. For SGL, include both the original implementation and its fixture-cleanup follow-up; the other two repositories each have one implementation commit. Compare the current upstream main to the manifest prerequisite and resolve any intervening changes in an isolated branch. Preserve history, avoid force-pushing main, and use whatever merge/PR workflow the future user explicitly requests. Update repository links and integration settings only as part of that later authorized work.

## Recover the exact commits on another machine

[handoff/statistics-v1/manifest.json](../handoff/statistics-v1/manifest.json) records bundle SHA-256 checksums, exact implementation commits, prerequisite commits, source repositories and requested destinations. Each bundle contains the implementation branch and requires the public upstream base history. This saves the exact tested commits without duplicating an entire upstream history.

If the existing `/workspace/SGL`, `/workspace/SplitStatsWeb` and `/workspace/SGL-Discord-Bot` checkouts survive, inspect their `git status`, `git log` and remotes first. Their local `feat/statistics-v1` branches already hold the commits above. Do not discard any newer user work.

For a fresh machine, normally clone `https://github.com/djcowchaser/SGL.git`, `https://github.com/djcowchaser/SplitStatsWeb.git`, `https://github.com/djcowchaser/SGL-Discord-Bot.git` and this repository, then use their main branches. Inspect existing work before switching or updating branches.

For fallback recovery from a bundle, clone this private backend repository and each matching public upstream, then fetch the bundle. Example for SGL, replacing the bundle path with the actual clone location:

```sh
git clone https://github.com/SGLifers/SGL.git SGL
cd SGL
git bundle verify /path/to/SplitStatsInfra/handoff/statistics-v1/SGL.bundle
git fetch /path/to/SplitStatsInfra/handoff/statistics-v1/SGL.bundle refs/heads/feat/statistics-v1:refs/heads/feat/statistics-v1
git switch feat/statistics-v1
git rev-parse HEAD
```

Repeat using each repository and its matching `.bundle`. Verify `HEAD` against the table/manifest. Clone full history, or fetch the manifest's prerequisite if using a shallow checkout. Check the bundle's SHA-256 against the manifest and run `git bundle verify` in the matching clone before importing.

The private staging pushes are already complete; do not repeat creation or initial push as a new task. Before further work, inspect current remote heads in case the user has since advanced them. The bundle checksums describe the delivered snapshots, including the Windows fixture-cleanup follow-up, and must be updated if a bundled snapshot is replaced.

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

## Staging CI and hosting

The new private copies retain the existing workflows. Dashboard validation, Discord service validation, SGL sharing validation and the Linux statistics collector workflow passed after the initial staging push. After the SQLite fixture-cleanup follow-up, [Windows CI](https://github.com/djcowchaser/SGL/actions/runs/45895069578) passed every test step and unsigned packaging. This verifies automated Windows/WPF checks; it does not verify capture from a running game or live AWS/Discord behavior.

The setup-guide Pages workflow failed because the new SGL repository has no configured Pages site (HTTP 404). SplitStatsWeb's Pages workflow passed its frontend checks/build, then failed when attempting to create a site with the integration (HTTP 403). These are staging hosting configuration issues. Neither failure is an AWS deployment or proof of a code/test failure. Do not enable public Pages hosting for the private copies merely to clear these checks; the user requested staging code and will move it later. Existing SGLifers hosting was not changed.

## Later rollout work, separate from staging delivery

[docs/deployment.md](deployment.md) is the operator guide. Deploy on the user's credentialed machine, initially disabled and preserving any live sharing/statistics budget pause. Supply the actual account/profile, guild, host/admin policy, bot-secret reference/public key, monitored email, cutoff topic and frontend origin. Bootstrap reviewed player mappings, wire/register signed commands, then configure client API URLs. Both SGL and SplitStatsWeb currently have empty statistics URLs, so they do not contact an undeployed backend.

Pilot on Windows with representative sanitized host logs: process/file identity, actual encoding/log grammar, timestamps, opt-out, interrupted capture, retries and authorization. Verify live AWS IAM, alarm/notification delivery, controlled budget pause/resume, DLQ handling and backup restoration, and complete browser visual/accessibility checks. These were not established by local tests or cross-compilation. No additional feature coding is currently planned for the initial log-first scope, but pilot findings may require fixes. Scoreboard/memory extraction remains a future feature.

The original source review used SplitgateHost commit `29a2ae2c2ffd1cecb291dad8824cd536b45ae024`. SplitStats and SplitStatsScoreboardReader were unavailable, and the user accepted SplitgateHost as sufficient evidence. Backend architecture/source/cost documentation here is authoritative; the copies under SGL record the original planning session. No secrets, private game logs or real AWS credentials should be added to the handoff.
