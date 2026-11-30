# Version one API

Public GET routes need no sign-in. POST intake and admin routes require a verified SGL bearer session and configured guild host/admin policy. Discord interactions require the original Ed25519 signature and the configured guild/admin role. No development bypass exists in the Lambda handlers.

- `GET /health`: identity, supported observation schemas, enabled state, supported native scoreboard profiles and season support.
- `GET /v1/stats/seasons`: active season ID and season labels/time intervals. Initial season includes retained community history until an administrator starts another season.
- `GET /v1/stats/metrics`: registered metric names, units and availability.
- `GET /v1/stats/modes`: available mode/rules projection IDs.
- `GET /v1/stats/matches?season=initial&mode=all`: newest ten community matches across modes, optionally filtered by season and mode projection ID. No cursor, arbitrary match-by-ID or historical pagination. Public rows exclude bots and include public player IDs for reviewed Discord profiles or provisional unlinked human profiles.
- `GET /v1/stats/medals`: individual all-time community medal counts, participating player counts and the top ten players per medal (with ties retaining their rank). Counts include linked and unlinked humans, including those outside the top ten. There are no season, mode, player, team or match filters. Known bots and unlinked participants whose bot identity is unknown never contribute to these totals.

Provisional profiles expose `identityStatus: "unlinked"` and `identityBasis: "game_name"` or `"match_participant"` throughout search, profiles, match rows, medal leaders and rankings. They use separate opaque `unlinked_...` public IDs and contain no Discord identity. Game-name profiles group exact NFC/casefold-normalized observed spellings, without fuzzy matching or automatically treating a truncated name as the full name. Duplicate names within a match receive separate match-participant profiles. Names can be shared or spoofed, so provisional totals do not verify a person. Admin alias/per-match repairs replace prior contributions, moving reviewed history to Discord profiles without double counting; zero-contribution profiles leave search/rankings. Retiring an alias respects its effective interval.
- `GET /v1/stats/leaderboards?mode=all&metric=medals.total`: rankings. A mode can be the ID returned by `/modes`; `scope` defaults to `community`. `limit` is 1–100; `cursor` is opaque, bound to filters/projection revision, and advances ranking rows only.
- `GET /v1/stats/players?prefix=...`: bounded name-prefix search.
- `GET /v1/stats/players/{id}`: sanitized profile, totals and coverage.
- `GET /v1/stats/players/{id}/matches`: newest ten entries, without history parameters.
- `GET /v1/stats/modes/{projection-id}/matches`: newest ten mode entries, without history parameters.
- `GET /v1/stats/tournaments` and `/tournaments/{id}`: approved event metadata; use its explicit `scope` for event rankings.
- `POST /v1/stats/observations`: schema-v1 body and `Idempotency-Key` equal to `observationId`; 202 receipt means durable receipt, not publication. Same ID/body returns the receipt; conflicting reuse returns 409. A collector ID is bound to its first authenticated host.
- `GET /v1/stats/receipts/{id}`: authenticated submitting host only. Status is received/processing/published/needs_review/rejected.
- `POST /v1/stats/admin/aliases`: admin-only action link/alias-add/alias-remove/resolve with discordId, gameName, optional effectiveFrom/effectiveTo and reason; Idempotency-Key is the durable admin request ID.
- `POST /v1/stats/admin/import`: admin-only event-scoped observation intake with the same idempotency contract.
- `POST /v1/stats/admin/seasons`: admin-only rollover with `{"id":"season-id","label":"Season label"}`. Repeating the active ID and label is idempotent; retired IDs cannot be reused. Existing matches keep their assigned season.
- `GET /v1/stats/jobs/{id}`: admin-only job result.
- `POST /v1/stats/discord/interactions`: guild-only signed `/stats` commands. Signed PING gets an immediate PONG. Authorized commands get a type-5 ephemeral deferred response only after durable enqueue; the worker edits the original private reply with the result. Invalid signatures/guilds/roles never enqueue.

No arbitrary historical match-by-ID route or archive URLs are public. Enrichment must reuse the exact matchKey and participant IDs, increase sourceRevision for corrections, and never rewrite log rounds/medals. Cross-source contradictory metrics become unknown. Bot identities must be explicit; no name-based bot guessing occurs. Unverified log clock values can retain `sourceTimestampRaw` and null UTC timestamps; recent sorting then explicitly falls back to receipt time.

Community metrics, modes, rankings, player profiles/search and recent-match routes accept `season=<id>`. Omitting it preserves all-community behavior. Recent-match endpoints still return at most ten entries and reject arbitrary history parameters; `season` is a filter, not pagination. Match season assignment uses a verified end timestamp when available, otherwise original receipt time. Later scoreboard enrichment, corrections and alias repairs retain that assignment.

Schema-v1 observations may contain the additive `scoreboard` evidence profile `ue4ss-postgame-v1`. It is accepted only for the verified game build and supported complete host matches, with empty client participants, unknown mode/rules, unverified clock and null UTC times. The server binds unique native row names to a valid game-log observation for the same match and map, resolves reviewed Discord aliases, excludes bots, and maps supported labeled display values. Raw object paths and game identifiers are not part of this projection. See [native scoreboard interpretation](../docs/native-scoreboards.md) for bounds, supported columns and uncertainty handling. Public match summaries expose bounded coverage, rather than raw native rows or private diagnostics.

Optional `scoreboard.modeName` carries the displayed base mode name (up to 128 characters). Optional `scoreboard.customMap` carries `{name, author?, fileId, saveId, source:"host_lobby_map_file_ids"}`; IDs are nonzero UUIDs. Rows may include `gameTeamId` (integer 0–31) and `teamName`. Team IDs resolve log outcome names independently of display group order. Custom-map titles are validated against both loaded IDs by the collector and exposed with bounded map metadata in public match summaries. Raw player IDs and native object references remain local. KOTH `objective.hill_time` is expressed in seconds.

For multi-round matches, public `result.rounds` contains `{ordinal, winner, winnerKind, draw, scores:[{name,value}], scoreKind:"round_points", endedReason}`. Names remain null when the source has no reliable team mapping. The overall `result.scores` remains the match result, including `scoreKind:"round_wins"` for Takedown regardless of the displayed mode name.

Public projection responses contain `dataRevision` and `computedAt`. Rankings and profiles can briefly retain the previous snapshot while indexing; failed jobs remain recoverable through pending dispatch and operator diagnostics. API responses cache for 30 seconds. Public frontend configuration contains only the service URL, never bearer tokens or bot/AWS credentials.

Discord callback tokens exist only in encrypted private queue messages and memory, are never logged or returned publicly, and expired callbacks are discarded. Mutating commands retain their interaction ID as the durable request identity on retry.

## Administrator web review

The public site includes `admin.html`; every private endpoint independently verifies the SGL session and current server administrator policy. The browser uses the existing PKCE sign-in through `/v1/stats/admin/auth/start` and `/poll` (no additional Discord redirect URL), keeps its bearer session only in memory, and revokes it through `/logout` on sign-out. No token or roster is stored in browser storage or public HTML.

- `GET /v1/stats/admin/me`: current authorized administrator profile.
- `GET /v1/stats/admin/names?after=...&includeLinked=1`: a bounded page of observed game names. Known bots are omitted; ambiguous participant names remain explicit. The cursor advances observed-name rows even if linked rows were filtered out.
- `GET /v1/stats/admin/members?after=...` or `?search=...`: a private page/search of verified guild members, excluding bots and pending members. Requires the application's Server Members intent. Only ID, username and display name are returned.
- `POST /v1/stats/admin/aliases/bulk`: `{"links":[{"gameName":"original Steam name","discordId":"member ID"}],"dryRun":true}` previews at most 25 rows without writes. `dryRun:false` requires an Idempotency-Key and submits durable per-row jobs after validating the whole batch. Current membership is checked server-side. Collisions in either the full or derived name prevent submission; worker-side checks handle concurrent changes.
- `GET /v1/stats/admin/batches/{id}`: private per-row publication/rejection status. Retry an uncertain save with the same key and unchanged rows; changing the payload under an existing batch identity is rejected.

Name registration preserves the original spelling and also indexes its first 20 Unicode characters, truncating before NFC/casefold comparison. Original and log spellings share ownership intervals and retirement. Different Discord accounts cannot reserve overlapping derived names; explicit per-participant resolution remains necessary for genuinely shared/ambiguous names. Adding or reapplying a full-name alias backfills both spelling variants without uploading the match again. Previously registered long aliases should be reapplied once to populate the new derived index; original receipts and observations remain unchanged.
