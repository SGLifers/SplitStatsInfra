"""Ratio inputs aggregated only across matches with every required counter."""
import math
from fractions import Fraction

DEFINITIONS = {
    'kdr': (('combat.kills',), 'combat.deaths'),
    'kda': (('combat.kills', 'combat.assists'), 'combat.deaths'),
    'shotAccuracy': (('combat.hits',), 'combat.shots_fired'),
    'headshotAccuracy': (('combat.precision_hits',), 'combat.shots_fired'),
    'portalsPlacedEntered': (('portals.placed',), 'portals.entered'),
    'avgKills': (('combat.kills',), 'matches'),
    'avgDeaths': (('combat.deaths',), 'matches'),
    'avgAssists': (('combat.assists',), 'matches'),
    'avgDamage': (('combat.damage',), 'matches'),
    'avgXP': (('experience.xp',), 'matches'),
}

CALCULATED = {
    'kdr': ('KDR', 'ratio', 'Kills ÷ deaths'),
    'kda': ('KDA', 'ratio', '(Kills + assists) ÷ deaths'),
    'shotAccuracy': ('Shot accuracy', 'percent', 'Hits ÷ shots fired'),
    'headshotAccuracy': ('Headshot accuracy', 'percent', 'Precision hits ÷ shots fired'),
    'winRate': ('Win rate', 'percent', 'Wins ÷ matches with a verified player result'),
    'portalsPlacedEntered': ('Portals placed / entered', 'ratio', 'Portals placed ÷ portals entered'),
    'avgKills': ('Average kills', 'average', 'Kills ÷ matches with recorded kills'),
    'avgDeaths': ('Average deaths', 'average', 'Deaths ÷ matches with recorded deaths'),
    'avgAssists': ('Average assists', 'average', 'Assists ÷ matches with recorded assists'),
    'avgDamage': ('Average damage', 'average', 'Damage ÷ matches with recorded damage'),
    'avgXP': ('Average XP', 'average', 'XP ÷ matches with recorded XP'),
}


def paired_totals(contributions):
    result = {key: {'numerator': 0, 'denominator': 0, 'coveredMatches': 0} for key in CALCULATED}
    for row in contributions:
        if row.get('outcome') in ('win', 'loss', 'draw'):
            result['winRate']['numerator'] += int(row['outcome'] == 'win')
            result['winRate']['denominator'] += 1
            result['winRate']['coveredMatches'] += 1
        metrics = row.get('metrics', {})
        for key, (numerators, denominator) in DEFINITIONS.items():
            values = [metrics.get(name) for name in (*numerators, denominator)]
            if not all(type(value) in (int, float) and math.isfinite(value) and value >= 0 for value in values):
                continue
            aggregate = result[key]
            aggregate['numerator'] += sum(metrics[name] for name in numerators)
            aggregate['denominator'] += metrics[denominator]
            aggregate['coveredMatches'] += 1
    return result


def calculated_boards(profiles):
    """Rank exact fractions; infinity stays a JSON-safe explicit value kind."""
    boards = {}
    for key, (_, unit, _) in CALCULATED.items():
        candidates = []
        for profile in profiles:
            summary = profile.get('ratios', {}).get(key, {})
            n, d, covered = (summary.get(k) for k in ('numerator', 'denominator', 'coveredMatches'))
            if (type(covered) is not int or covered <= 0 or
                    not all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in (n, d))):
                continue
            infinite = d == 0 and n > 0 and unit == 'ratio'
            if d == 0 and not infinite:
                continue
            fraction = Fraction(n) / Fraction(d) if d else Fraction(0)
            identity = {k: profile[k] for k in ('playerId', 'displayName', 'identityStatus', 'identityBasis') if k in profile}
            candidates.append(((int(infinite), fraction), {**identity, **summary,
                'value': None if infinite else float(fraction) * (100 if unit == 'percent' else 1),
                **({'valueKind': 'infinity'} if infinite else {})}))
        candidates.sort(key=lambda item: (-item[0][0], -item[0][1], item[1]['playerId']))
        previous, rank, rows = None, 0, []
        for index, (value, row) in enumerate(candidates, 1):
            if value != previous:
                rank = index
            rows.append({**row, 'rank': rank}); previous = value
        boards['calculated.' + key] = rows
    return boards
