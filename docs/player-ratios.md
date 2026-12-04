# Player performance ratios

Public player profiles expose `ratios` with `kdr`, `kda`, `shotAccuracy` and `headshotAccuracy`. Each contains numeric `numerator`, `denominator` and `coveredMatches`, not a JSON infinity or a pre-rounded percentage.

| Ratio | Numerator | Denominator |
| --- | --- | --- |
| KDR | Kills | Deaths |
| KDA | Kills + assists | Deaths |
| Shot accuracy | Hits | Shots fired |
| Headshot accuracy | Precision hits | Shots fired |

Every ratio uses only contributions containing all required counters from the same match. Explicit zero qualifies; missing or conflicted counters do not. Inputs are summed over the full selected scope before division, rather than averaging match ratios or mixing unmatched lifetime totals. The profile's recent history remains limited to ten matches, independently of these full-history aggregates. Corrections, identity changes and seasons use the same canonical contributions as other public metrics.

The dashboard formats KDR/KDA to two decimals and percentages to one decimal, showing matched-match coverage and each formula. Positive kills with zero deaths display infinity; zero over zero and percentages without attempts display unknown. Native hits may count differently across weapons, so rates are not silently clamped to 100 percent. These are recorded native counter ratios, not a claim that all weapon projectile/pellet semantics have been verified.

Normal publication refreshes ratios when a profile changes. Existing profiles can be updated with `scripts/refresh-player-ratios.py`: preview first, then apply bounded batches with a required backup directory. Only derived public profile fields, their revision and refresh time change. The operation does not replay captures or alter observations, identities, numeric totals, medals, contributions or leaderboard standings.

## Playlist views

Profiles also contain `segments.arena` and `segments.arena_royale`, each with its own totals, coverage, medals, ratio inputs, match count and latest ten contributions. These are calculated over the full selected season/all-time contribution set, independently of the latest ten global matches. Global includes all contributions. Arena includes recorded non-Royale modes, excluding unknown modes and Race; unclassified matches remain in Global and in the `distribution.other` count. No general win metric or headshot-kill metric is inferred from Royale wins, precision hits or XP.

The game-style player page uses dense overview cells, performance rings and an XP chart whose bars open their match details. KDA has no maximum, so its arc is decorative. Shot accuracy uses a real percentage arc when native counters fall within 0–100%; out-of-range values retain their actual numeric value and an explanatory note. Averages divide each metric by its own covered-match count. The medals table remains all-time for the selected playlist, while overview medal awards follow the selected season.

The same bounded profile-refresh command now populates segments and distribution as well as ratios, without changing stored numeric totals or original matches.

## Game-style profile rollout (2026-12-04)

Backend `b5b400f` was deployed to the existing `splitstats` stack in account `633398616560`, `us-west-2`. All four Lambda package hashes matched the locally built package, the stack completed successfully, and deployment preserved the existing unpaused budget state. No new infrastructure or permission policy was introduced.

The bounded refresh updated 380 public projections across community and initial-season scopes, with a separate before-image for every changed projection. Verification confirmed that original totals, medals, identities, recent global matches and other non-derived fields were preserved. Segment counts and latest-ten limits were checked for every updated profile. Eighteen projections had no original match-count coverage; that missing value was preserved.

SplitStatsWeb `f78f070` adds Global/Arena/Arena Royale navigation, a dense overview, paired ratio rings, clickable recent-match XP bars, additional native counters and averages, and the existing searchable/sortable all-time medals table. XP is labeled explicitly rather than being presented as a comparable objective score across modes. Playlist changes apply to totals, ratios, recent matches and medals; ranked P2P cards remain independent.

Validation: 153 backend tests, 70 frontend tests, five archive tests and the static build passed. Browser checks covered the desktop layout, playlist switching, XP-to-match navigation and narrow mobile layouts; temporary viewport overrides were reset. The SGL executable, running game and collector were not changed by this rollout. General match wins, headshot kills, revives, rounds survived and portal kills remain unknown rather than being inferred from other counters.
