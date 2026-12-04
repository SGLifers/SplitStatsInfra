"""Ratio inputs aggregated only across matches with every required counter."""
import math

DEFINITIONS = {
    'kdr': (('combat.kills',), 'combat.deaths'),
    'kda': (('combat.kills', 'combat.assists'), 'combat.deaths'),
    'shotAccuracy': (('combat.hits',), 'combat.shots_fired'),
    'headshotAccuracy': (('combat.precision_hits',), 'combat.shots_fired'),
}


def paired_totals(contributions):
    result = {key: {'numerator': 0, 'denominator': 0, 'coveredMatches': 0} for key in DEFINITIONS}
    for row in contributions:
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
