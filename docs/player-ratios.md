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
