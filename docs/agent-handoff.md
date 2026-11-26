# Statistics implementation handoff

Updated 2026-11-26. This document is self-contained; the next agent should not need the prior chat. Start here before continuing delivery. The private Git bundles linked below preserve implementations that have not reached their destination repositories.

## Current task and authorization

The user requested implementation of log-first stat collection, cloud persistence and public visualization, with local testing. The latest delivery request is to **create private repositories under `djcowchaser` and push the three remaining implementations there**. The user will move them into the actual SGLifers repositories later. This replaces the earlier plan to push directly to SGLifers main or open PRs there.

The user also explicitly requested these handoff notes for a new agent session. Do not restart implementation or assume the commits have been lost. Do not deploy AWS or request AWS credentials for this handoff: the user will deploy from a different machine later. Infrastructure code includes the budget changes, but no live AWS resources or budgets were changed. Future user instructions determine any later deployment authorization.

## Delivery status and blocker

- `djcowchaser/SplitStatsInfra` exists, is private and is pushed to `main`. Backend implementation commit: `4eaafcbad69913309d4cdce2cb5ada16366005ee`; tournament manifest follow-up: `96a95c5541f04ce96c00d1c3bd07abec15824770`. This handoff is a subsequent documentation/recovery commit.
- The implementations in the table below are committed locally on `feat/statistics-v1`, with clean working trees. They are also preserved in this repository's bundles, so an ephemeral workspace is not required for recovery.
- Direct pushes to all three SGLifers repositories returned HTTP 403, `Permission to ... denied to djcowchaser`. Fork creation and SGL feature-branch creation also returned 403, `Resource not accessible by integration`.
- Creating the requested private repositories with `gh repo create ... --private` failed with GraphQL `Resource not accessible by integration`. REST `POST /user/repos` for `SGL` also failed with HTTP 403. No new staging repository was created by this session.
- GitHub reports the user's account has admin/push access, but the connected app lists only the `djcowchaser` installation. The environment's push diagnostic could not verify connector access and returned no organization recovery URL. Do not conclude that account-level write permission proves the integration can create/push organization repositories.
- To finish delivery, the connector must gain repository-creation access, or the user can create the three empty private repositories through GitHub and let the agent push to them. The existing private SplitStatsInfra repository accepts pushes with the current connection.

| Source repository | Requested private staging destination | Tested implementation commit |
| --- | --- | --- |
| `SGLifers/SGL` | `djcowchaser/SGL` | `a381cee31b97e68b8abe84ad695ac5222ffb216e` |
| `SGLifers/SplitStatsWeb` | `djcowchaser/SplitStatsWeb` | `9cbb662e3455dff2bae53c7a35eca122ecabd66c` |
| `SGLifers/SGL-Discord-Bot` | `djcowchaser/SGL-Discord-Bot` | `cd3b6bb86e1643092eb067ff0ce0ff0d0303b8fc` |

Verify new destinations are private before pushing. Preserve source history and original upstream remotes; add a separate `staging` remote. Push the tested implementation to the staging repository's `main`, without force. Inspect unexpected existing content rather than overwriting it. Creating PRs or merging into SGLifers is not the current delivery task; the user plans that later.

## Recover the exact commits on another machine

[handoff/statistics-v1/manifest.json](../handoff/statistics-v1/manifest.json) records bundle SHA-256 checksums, exact implementation commits, prerequisite commits, source repositories and requested destinations. Each bundle contains the implementation branch and requires the public upstream base history. This saves the exact tested commits without duplicating an entire upstream history.

If the existing `/workspace/SGL`, `/workspace/SplitStatsWeb` and `/workspace/SGL-Discord-Bot` checkouts survive, inspect their `git status`, `git log` and remotes first. Their local `feat/statistics-v1` branches already hold the commits above. Do not discard any newer user work.

For a fresh machine, clone this private repository and each matching public upstream, then fetch the bundle. Example for SGL, replacing the bundle path with the actual clone location:

```sh
git clone https://github.com/SGLifers/SGL.git SGL
cd SGL
git bundle verify /path/to/SplitStatsInfra/handoff/statistics-v1/SGL.bundle
git fetch /path/to/SplitStatsInfra/handoff/statistics-v1/SGL.bundle refs/heads/feat/statistics-v1:refs/heads/feat/statistics-v1
git switch feat/statistics-v1
git rev-parse HEAD
```

Repeat using each repository and its matching `.bundle`. Verify `HEAD` against the table/manifest. Clone full history, or fetch the manifest's prerequisite if using a shallow checkout. Check the bundle's SHA-256 against the manifest and run `git bundle verify` in the matching clone before importing.

After the user has made the private destination available and access is verified:

```sh
gh api repos/djcowchaser/SGL --jq '{full_name,private,permissions}'
git remote add staging https://github.com/djcowchaser/SGL.git
git push staging HEAD:main
```

Use equivalent commands for the other two repositories. If `staging` already exists, inspect its URL first. Verify remote `main` matches the expected commit and that the repository is private after pushing. Report the three actual repository links and any remaining blockers. No secret values are stored in the bundles.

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
- SGL: **27** portable parser/journal/mock-upload assertions passed. Windows desktop and Hosting-check projects cross-compiled on Linux without warnings. **43** existing sharing tests, mocked PowerShell deployment/control tests and sharing CloudFormation lint passed.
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

## Later rollout work, separate from staging delivery

[docs/deployment.md](deployment.md) is the operator guide. Deploy on the user's credentialed machine, initially disabled and preserving any live sharing/statistics budget pause. Supply the actual account/profile, guild, host/admin policy, bot-secret reference/public key, monitored email, cutoff topic and frontend origin. Bootstrap reviewed player mappings, wire/register signed commands, then configure client API URLs. Both SGL and SplitStatsWeb currently have empty statistics URLs, so they do not contact an undeployed backend.

Pilot on Windows with representative sanitized host logs: process/file identity, actual encoding/log grammar, timestamps, opt-out, interrupted capture, retries and authorization. Verify live AWS IAM, alarm/notification delivery, controlled budget pause/resume, DLQ handling and backup restoration, and complete browser visual/accessibility checks. These were not established by local tests or cross-compilation. No additional feature coding is currently planned for the initial log-first scope, but pilot findings may require fixes. Scoreboard/memory extraction remains a future feature.

The original source review used SplitgateHost commit `29a2ae2c2ffd1cecb291dad8824cd536b45ae024`. SplitStats and SplitStatsScoreboardReader were unavailable, and the user accepted SplitgateHost as sufficient evidence. Backend architecture/source/cost documentation here is authoritative; the copies under SGL record the original planning session. No secrets, private game logs or real AWS credentials should be added to the handoff.
