# Calculated leaderboards

Calculated values are projections of full canonical player history within the selected community season and optional mode/rules scope. They do not read the latest-ten sample or average already-rounded ratios. The public `metrics` catalog and `leaderboards` route expose these separately under `calculated.*`, without allowing clients to submit them as native counters.

| Key | Formula |
| --- | --- |
| `kdr` | Kills / deaths |
| `kda` | (Kills + assists) / deaths |
| `shotAccuracy` | Hits / shots fired |
| `headshotAccuracy` | Precision hits / shots fired |
| `winRate` | Wins / matches with a verified player result |
| `portalAccuracy` | Portals fired / portals placed (operator-selected direction) |
| `avgKills`, `avgDeaths`, `avgAssists`, `avgDamage`, `avgXP` | Counter / matches with that counter |

Each calculation includes only matches with all of its required inputs. Explicit zero is different from missing. Draws count as completed non-wins; unknown outcomes do not count as losses. Player outcomes require a unique original FFA name or the captured native team mapping derived from actual game team IDs. Display order, XP, kills and Discord display names cannot establish a winner. Takedown uses the existing validated series result, not its final round alone. Bots and placeholder profiles are excluded under the existing projection policy.

Rank order compares exact fractions. Equal fractions share a competition rank, independently of display rounding. Positive non-percentage ratios with a zero denominator sort first and use `valueKind: infinity` with JSON `value: null`; zero/zero is unavailable. Percentages remain honest about native counting and are not clamped. No minimum match-count threshold is applied; rows retain numerator, denominator and matched-match count. Portal accuracy uses the existing verified placement and firing counters, not portal traversal.

The web Stats dropdown has Raw Stats, Calculated Stats and Medals groups. Historical pre-P2P boards offer only their preserved raw statistics; independent top-100 snapshots cannot be joined to fabricate ratios. Player pages also show verified win rate and portal accuracy.

## Refreshing existing projections

After deployment, run `scripts/refresh-player-ratios.py` in bounded batches for each existing public scope. It derives missing player outcomes read-only from retained canonical matches and current identity resolution, updates only public derived fields, and requires a local before-image directory for `--apply`. Original observations, contributions, totals, identities and root recent-match lists are preserved. Newly indexed contributions carry the verified player outcome for future publications.

Once all profiles for a scope are refreshed, run the same command with `--board --scope <scope> --apply --backup-dir <directory>`. This creates a new immutable board snapshot and moves its existing pointer, retaining all raw leaderboard rows, medals and match history. Board before-images include the prior pointer and document; the previous immutable S3 snapshot remains available for restoration. Use a distinct ignored backup directory for each rollout. The service availability/budget latch is checked under the existing guild lock before applying either operation.

For a newly added counter-only calculation, `--calculation portalAccuracy` updates just that calculation's root and existing playlist ratio inputs, preserving verified result inputs, totals, distribution and recent histories. It reads full canonical contributions without repeating outcome/identity lookups. Refresh the scope's board afterward as above; obsolete calculated keys are removed from the new snapshot. A full refresh should be used first if older profiles do not yet have playlist segments.
