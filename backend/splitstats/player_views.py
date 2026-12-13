"""Game-style playlist views, calculated from full canonical player history."""
from .ratios import paired_totals
from .relationships import public_recent
from .weapons import summarize as weapon_summary


def playlist(row):
    mode = row.get('mode')
    if mode == 'arena_royale':
        return 'arena_royale'
    if mode and mode not in ('unknown', 'race'):
        return 'arena'
    return 'other'


def summarize(rows):
    totals, coverage, medals = {}, {}, {}
    for row in rows:
        for key, value in row.get('metrics', {}).items():
            if value is not None:
                totals[key] = totals.get(key, 0) + value
                coverage[key] = coverage.get(key, 0) + 1
        for key, value in row.get('medals', {}).items():
            medals[key] = medals.get(key, 0) + value
    return {'totals': {'totals': totals, 'coverage': coverage, 'medals': medals},
            'ratios': paired_totals(rows), 'matchCount': len(rows),
            'recent': [public_recent(row) for row in sorted(rows, key=lambda row: (row.get('sortTime', ''), row.get('id', '')), reverse=True)[:10]],
            'weaponStats':weapon_summary(rows)}


def profile_views(contributions):
    groups = {key: [] for key in ('arena', 'arena_royale', 'other')}
    for row in contributions:
        groups[playlist(row)].append(row)
    return {'segments': {key: summarize(groups[key]) for key in ('arena', 'arena_royale')},
            'distribution': {key: len(rows) for key, rows in groups.items()}}
