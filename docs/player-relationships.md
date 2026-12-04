# Player matchups

Player profile projections expose `relationships` at the root and in the Arena / Arena Royale segments. Each contains `enemy`, `victim` and `handHolder`, with independent `byCount` and `byPercentage` leaders. These follow the selected all-time/season and playlist scope over full recorded history; latest-ten match limits do not restrict the calculation.

| Category | Count | Percentage denominator |
| --- | --- | --- |
| Enemy | Matches lost to that opponent | Qualifying matches as opponents |
| Victim | Matches won against that opponent | Qualifying matches as opponents |
| Hand Holder | Matches won together | Qualifying matches as teammates |

Every pair counts once per eligible completed match. Takedown uses the existing verified series outcome, not individual rounds. Team membership requires native rows bound to actual game-team IDs; display order, kills and XP do not identify winners. FFA opponents never become teammates. In multi-team/FFA matches, two losing players can have an opponent meeting without either receiving a win/loss-against credit. Only the actual winner beats an opponent. Known draws contribute meetings but no wins/losses. Unknown results or unverifiable team assignments are excluded. These are match outcomes, not combat kill attribution or a measure of who carried a teammate.

Bots, placeholder profiles, self-pairs and conflicting duplicate identities are excluded. Linked and provisional human IDs follow the existing identity policy. Opponent and teammate names are resolved from current profile records. Match revisions replace existing evidence; bot reclassification, links, unlinks and identity merges rebuild all affected participants' contributions, including their peers. No separate Discord identity is inferred from these relationships.

Count leaders require a positive count. Percentage leaders also require at least 10 qualifying meetings with that individual in the selected scope. Exact fractions determine rate ordering. Equal values are reported with `tiedCount` (additional tied players); the displayed representative is chosen by more qualifying meetings, then stable player ID. Each leader includes `playerId`, current `displayName`, count, matches and percentage. No winner is fabricated for empty/insufficient histories.

Pair evidence lives inside existing canonical per-player match contributions. No new table or infrastructure is required. Only bounded leader summaries are added to public profiles; per-match pair maps are omitted from recent-match API responses. Public reads use precomputed profiles and do not scan match history.

## Existing-history refresh

The full `scripts/refresh-player-ratios.py` operation now derives missing pair evidence read-only from retained canonical matches and identity resolution. Apply bounded batches for existing public scopes with a required, distinct backup directory. It updates only derived public profile fields, refresh timestamps and revisions; original observations, contribution rows, totals and global recent histories remain intact. Targeted counter refreshes retain the relationship summaries. A board refresh is unnecessary because these are personal profile statistics.
