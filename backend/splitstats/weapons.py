"""Per-match native weapon evidence and bounded public weapon summaries."""
import json
from pathlib import Path

CATALOG = json.loads((Path(__file__).parent / 'data' / 'weapons.json').read_text())
FIELDS = {'kills', 'assists', 'shotsFired', 'hits', 'precisionHits', 'reloads', 'headshotKills'}
METRICS = {'kills':'combat.kills', 'assists':'combat.assists', 'shotsFired':'combat.shots_fired',
           'hits':'combat.hits', 'precisionHits':'combat.precision_hits', 'reloads':'combat.reloads','headshotKills':'combat.headshot_kills'}
MAX_PUBLIC_ITEMS = 128


def evidence(native, allow_kills=True):
    """Called only after native-counter validation; portal counters stay global."""
    result = []
    for row in native.get('weapons', []):
        counts = {k:v for k,v in row['counts'].items() if k in FIELDS and (k != 'kills' or allow_kills)}
        if counts:
            result.append({'item':row['item'].lower(), 'counts':counts})
    return sorted(result, key=lambda row:row['item'])


def known(rows, metrics):
    """Conflicted/unknown whole-player counters cannot become weapon assertions."""
    return [{'item':row['item'], 'counts':counts} for row in rows
            if (counts := {k:v for k,v in row['counts'].items() if metrics.get(METRICS[k]) is not None})]


def summarize(contributions):
    items = {}
    for match in contributions:
        for row in match.get('weaponStats', []):
            item = row['item']
            target = items.setdefault(item, {'item':item, **CATALOG.get(item, {'name':'Unidentified weapon · '+item[-8:].upper(), 'kind':'unknown'}),
                'counts':{}, 'coverage':{}, 'matches':0, 'ratios':{key:{'numerator':0, 'denominator':0, 'coveredMatches':0}
                    for key in ('shotAccuracy','headshotAccuracy')}})
            target['matches'] += 1
            for key, count in row['counts'].items():
                target['counts'][key] = target['counts'].get(key, 0) + count
                target['coverage'][key] = target['coverage'].get(key, 0) + 1
            for key, numerator in (('shotAccuracy','hits'), ('headshotAccuracy','precisionHits')):
                if numerator in row['counts'] and 'shotsFired' in row['counts']:
                    ratio = target['ratios'][key]
                    ratio['numerator'] += row['counts'][numerator]
                    ratio['denominator'] += row['counts']['shotsFired']
                    ratio['coveredMatches'] += 1
    rows = sorted(items.values(), key=lambda row:(row['kind']=='unknown', row['name'].casefold(), row['item']))
    return {'profile':'weapon-stats-v1', 'rows':rows[:MAX_PUBLIC_ITEMS], 'omittedItems':max(0,len(rows)-MAX_PUBLIC_ITEMS)}


def public_match(rows):
    return summarize([{'weaponStats':rows}])
