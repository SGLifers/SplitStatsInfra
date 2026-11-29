# Native scoreboards and seasons

The optional `scoreboard` field extends the version-one observation contract. SGL submits it as a separate source with the original collector, generation and match offset. The original game-log observation remains immutable. Receipt ownership, collector ownership, private archives, idempotent delivery and source revisions use the existing intake and processing path.

## Interpretation

`ue4ss-postgame-v1` accepts the P2P executable SHA-256 `619E4753E2F68C721764A19AFE61B01DAEE723BEAA946EF94EC6BB4E0C7C5747` validated by the capture pilots. A game update needs a reviewed profile/build update. The payload includes column labels, display strings, native FFA flag, row IDs, names, bot flags and opaque group indices. Process IDs, native object paths, raw game IDs and unlabelled raw counters are not uploaded.

The server binds uniquely matching normalized names to existing log participants. Duplicate names remain unresolved. Explicit bot flags exclude bots even if an alias exists. Discord ownership comes only from reviewed server aliases or admin resolution; the client does not submit Discord identity claims.

| Display label | Metric | Supported modes |
| --- | --- | --- |
| XP | `experience.xp` | TDM, FFA, KOTH, Takedown |
| Kills | `combat.kills` | TDM, FFA, KOTH, Takedown |
| Deaths | `combat.deaths` | TDM, FFA, KOTH, Takedown |
| Damage | `combat.damage` | TDM, FFA, KOTH, Takedown |
| Hill Time | `objective.hill_time` | KOTH; unit explicitly unverified |

Only unambiguous, nonnegative integer display values, optionally grouped with English thousands separators, become totals. Zero is known zero. Unsupported formats, duplicate labels and unknown columns remain unknown; their original strings stay in the private observation. A raw score or KillPlusAssistCount never supplies a named metric. The scoreboard refines generic Deathmatch to FFA using its FFA flag, or to TDM when the flag is false and exactly two native groups exist. Exact loadout/rules variants remain unknown.

Native enrichment requires a complete authoritative log match and matching map. It cannot supply outcomes, medals, verified match timestamps or active-play duration. An incompatible enrichment that arrives first is rejected when the log arrives, without blocking the valid log. Later enrichment replaces contributions for the same match rather than adding another match. Public player and gamemode histories remain capped at ten. Public match summaries expose coverage and unmapped column labels, never private native diagnostics or bot rows.

## Seasons

`GET /v1/stats/seasons` returns the active season and retained season metadata. Initially, every collected community match belongs to `initial` (Initial season). Public metrics, modes, rankings, player profiles and latest-ten endpoints accept `season=<id>`; requests without a season retain the existing all-community behavior. Objective totals remain scoped to a mode.

Season assignment is retained on the private match record. A late scoreboard or alias repair cannot move a match to the current season. New matches use verified end time when available, otherwise the original receipt time. Admin-only `POST /v1/stats/admin/seasons` with `{"id":"season-2","label":"Season 2"}` closes the active interval and starts a new season at the service's current UTC time. IDs cannot be reused; retrying the same active ID/label is idempotent. Rollover retains previous public projections and history.

The operator can also run `scripts/manage-seasons.py --profile PROFILE --account-id ACCOUNT --start-season season-2 --label "Season 2"` to preview a rollover, then append `--apply`. This uses the existing AWS operator identity and writes an audit record. It does not bypass service-disabled or budget-paused state.

For the initial rollout, migrate existing community projections using `scripts/manage-seasons.py --profile PROFILE --account-id ACCOUNT --limit 8`, inspect its dry-run result, then append `--apply`. Repeat with `--after <nextCursor>` until the cursor is null. Each record is reloaded under the guild lease. Retry is idempotent; old overall contributions stay in place. This operation adds season projections without creating observations or guessing identities.

## Rollout

Run backend, contract, collector and frontend tests, then deploy the backend package using the existing deployment script, preserving stack policy and budget pause. Migrate initial-season projections before publishing the season-aware frontend. Confirm `/health` advertises `scoreboardProfiles: ["ue4ss-postgame-v1"]` and `seasonSupport: true`. Only then enable the client with `scripts/configure-statistics.ps1 -ApiUrl API -EnableScoreboards` and rebuild.

Previously captured local records are not automatically uploaded. Validate them offline; host a new match for the live collector pilot. Raw capture JSON stays local. New scoreboard observations use the existing authenticated API, SQS worker, DynamoDB and S3; no new infrastructure or Discord permissions are required.
