# Per-weapon statistics

SGL already uploads validated `nativeCounters.weapons` entries at postgame. This update requires no collector change or game restart. Original observations stay immutable.

The service retains weapon evidence through scoreboard enrichment, canonical participants and each player's per-match contribution. Corrections replace the contribution for that match; duplicate receipts do not add counts. Public match/player APIs expose a `weaponStats` envelope with profile `weapon-stats-v1`, rows and `omittedItems`. A row has its original item identity, friendly catalog name/kind, known counts, per-counter match coverage, number of recorded matches and paired accuracy inputs.

Available fields are shots fired, hits, precision hits, reloads and assists. Weapon kills are accepted only in the already verified Gun Game context and only when the scoreboard omits its Kills column. Portal counters remain global and never create spurious weapon rows. Native counts must also be known in the consolidated participant; conflicted values are withheld. Missing counters are absent, explicit zero stays zero.

Shot accuracy is hits / shots fired; headshot accuracy is precision hits / shots fired. Inputs are accumulated only within a single weapon/match where both counters exist, then divided as weighted totals. A zero denominator is unavailable, not 0%. Projectile/pellet conventions may exceed 100%; percentages are not clamped. No weapon deaths, KDR, damage or unverified kill attribution is inferred.

The catalog contains the 36 loadout weapons and five equipment items from SGL's checked-in catalog. Unmapped IDs remain separate, visibly unidentified rows; they are never guessed or merged by display name. Player summaries are bounded to 128 items, preferring known items, with omitted variant counts explicit. Per-match raw evidence remains retained. Public recent-history copies omit weapon arrays to avoid duplicating large tables in DynamoDB profiles. At read time the API batch-reads at most ten public match projections and adds their weapon breakdowns; no private match archive is queried. Player matches accept `playlist=global|arena|arena_royale`, preserving the selected season and latest-ten behavior.

## Historical refresh

`scripts/refresh-weapon-stats.py` is a distinct operator command, dry-run by default. `--apply` requires `--backup-dir`. It processes at most five matches per batch, reconstructs validated latest observations and requires all non-weapon canonical fields to remain identical. It updates only weapon fields on canonical matches, contributions and public match projections, with before-images saved before writing. It never replays observations, edits identity links or writes numeric totals/medals/receipts. Partial runs are safely repeatable. Any unrelated consolidation difference is reported and skipped.

After matches, run the same script with `--profiles --scope community` (and each retained season/mode scope). This changes only weapon summaries in existing public profiles and their playlist segments, preserving totals, ratios, relationships, recent lists and identities. Use `nextCursor` to continue. Budget pauses and disabled statistics remain respected. Full DynamoDB backup and private per-document before-images belong under ignored `artifacts/`.

Backend tests cover match/profile/season/playlist propagation, corrected counts, duplicate delivery, alias linking, native kill restrictions, missing/zero and paired ratios, unknown/bounded catalogs, dry runs, repeatability and preservation of unrelated records. The frontend supplies searchable, sortable weapon tables on player pages and player-selectable match breakdowns, with escaping and responsive horizontal scrolling.

## Deployment verification, December 12, 2026

Runtime through `adf3562` and SplitStatsWeb `5427c9a` are deployed/published. All 186 backend and 80 frontend tests passed, including API-level playlist filtering; deployment preserved existing parameters and budget state. Four Lambda package hashes match the final artifact. Live all-time/initial-season profiles and all three playlist histories return the expected weapon summaries, and the published tables were checked in a background browser.

The historical refresh enriched 80 matches and 876 player projections across 46 scopes, with 3,252 per-document before-images and an available full-table backup. Sixteen matches were skipped when non-weapon canonical fields differed. The audit verified unchanged unrelated fields; observations, archives, totals, medals, receipts and identity links were not rewritten. Six profiles received subsequent normal match updates during verification; their weapon summaries and match counts agree with current contributions. Unidentified item variants remain visible pending independent mapping verification.
