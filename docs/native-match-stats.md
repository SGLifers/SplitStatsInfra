# Optional native match counters

Scoreboard rows may supply `nativeMatchStats` with profile `gf1047-match-counts-v1`, readable match context, and `counts` containing any of:

| Field | Metric | Bound |
| --- | --- | --- |
| `mvps` | `performance.mvps` | 0–1 |
| `teamMvps` | `performance.team_mvps` | 0–1 |
| `bestOnTeam` | `performance.best_on_team` | 0–1 |
| `teabags` | `social.teabags` | 0–10¹² |

The context uses the same dimensions as `nativeCounters`, without weapon scope. If both extensions exist, their contexts must agree. Duplicate match MVPs or duplicate team awards within a scoreboard are rejected. Generic participant metrics cannot supply these fields without the native envelope. Existing integer, identity and bot exclusions remain in force.

The existing weapon counter envelope additionally accepts `headshotKills`, aggregated as `combat.headshot_kills`. Precision hits remain a separate metric.

These counters flow through the existing revision-safe match, player, leaderboard and weapon projections. Missing counters remain absent; no historical zeros are manufactured. Teabag name discovery is verified, but positive gameplay-count validation is pending in the collector. No tables or infrastructure resources were added.
