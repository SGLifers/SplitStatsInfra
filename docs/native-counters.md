# Native counter integration

The optional native-scoreboard row extension `nativeCounters` uses profile `gf1047-weapon-counts-v1`. Its contract accepts only readable context dimensions and bounded count fields grouped by unique native weapon IDs. Runtime pointers, FName indices/numbers and local context fingerprints are rejected. The existing executable allowlist and authoritative completed-match requirements still apply.

| Wire count | Public metric |
| --- | --- |
| kills (verified Gun Game only) | combat.kills |
| assists | combat.assists |
| shotsFired | combat.shots_fired |
| hits | combat.hits |
| precisionHits | combat.precision_hits |
| reloads | combat.reloads |
| portalsFired | portals.fired |
| portalsPlaced | portals.placed |

Each row has one shared team, gameMode, variantCategory, map, mapCategory and faction context, with optional platform. Known loadout/dependent-loadout item IDs distinguish weapons. Item IDs are case-insensitively unique. Counts are integers from zero to 10^12, with the same bound on each resulting total. The producer withholds mixed dimensions or overlapping stat/weapon entries rather than guessing how to combine them.

Arena Royale also preserves optional `context.biome`, originating from `GameStatsContext.Player.Biome`. It requires the Hangman native mode/map prefixes and both Hangman categories. The producer requires one identical biome across projected entries; different biome contexts are not merged. Inferno/North and Fracture/West captures verified this previously rejected dimension. Biome is evidence about counter scope, not a replacement for the separately captured readable arena name.

`scoreboards.metrics_for` derives these native metrics. Generic participant metrics cannot claim them. They flow through the existing canonical match, season, mode, all-time, leaderboard and player-history projections. Missing entries have no contribution or coverage; explicit zero contributes coverage. Source revisions replace previous contributions. Bots remain excluded from public player statistics. No new infrastructure or storage tables are introduced.

The native timed two-or-more-team timeout tie observed during validation is eligible only when all scored team labels occur once among the winners, scores are equal, and the exact native tie/reason tags agree. It is rendered as a draw, never as multiple winning teams. The original wire tags are preserved.

Validation uses synthetic C# producer fixtures, JSON Schema, service tests and frontend tests. Do not submit fixtures or replay private historical captures into production. Existing observations without this extension stay unchanged and do not acquire synthetic zeros. A fresh automatic match with the updated collector is the live rollout check.

## Gun Game kill fallback

A December 10, 2026 hosted Abyss trial verified 25 kills across 25 weapon contexts for `PortalWarsGameVariant:GV_GunGame_FFA_Default`, category `VariantCategory.Arena.GunGame`. The final layout contained XP, Damage and Deaths, without Kills. `counts.kills` is accepted only with that mode/category and an Arena map category, plus a Gun Game FFA scoreboard. It fills a missing Kills column; displayed values (including zero), malformed values and duplicate columns retain their existing interpretation. Missing entries never become zero. Normal contribution replacement and deduplication apply. No frontend change is needed because this feeds the existing `combat.kills` metric, including ratios and standings. Historical observations are not replayed or guessed.
