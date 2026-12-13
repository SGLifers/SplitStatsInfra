"""Match-level opponent and teammate relationships, never kill attribution."""
from collections import Counter
from fractions import Fraction

from .outcomes import match_result
from .player_names import match_only
from .player_outcomes import player_outcome

MINIMUM_MATCHES = 10
CATEGORIES = {'enemy': ('lossesAgainst', 'opponentMatches'),
              'victim': ('winsAgainst', 'opponentMatches'),
              'handHolder': ('winsTogether', 'teammateMatches')}


def match_relationships(match, roster):
    """Roster keys are distinct resolved public IDs; ambiguous identities are omitted."""
    result = match_result(match)
    ffa = result['winnerKind'] == 'player'
    teams = match.get('scoreboardTeamNames', {})
    names = Counter(teams.values())
    known = {}
    for pid, participant in roster.items():
        if not participant or participant.get('isBot') is True or match_only(participant['displayName']):
            continue
        outcome = player_outcome(match, participant)
        if outcome not in ('win', 'loss', 'draw'):
            continue
        if ffa:
            if participant.get('ambiguousName'):
                continue
            side = pid
        else:
            name = participant.get('team')
            if 'teamIndex' not in participant or not name or names[name] != 1:
                continue
            side = next(key for key, value in teams.items() if value == name)
        known[pid] = (side, outcome)
    relationships = {pid: {} for pid in known}
    for pid, (side, outcome) in known.items():
        for other, (other_side, other_outcome) in known.items():
            if other == pid:
                continue
            teammate = not ffa and side == other_side
            relationships[pid][other] = {
                'opponentMatches': int(not teammate), 'teammateMatches': int(teammate),
                'winsAgainst': int(not teammate and outcome == 'win' and other_outcome == 'loss'),
                'lossesAgainst': int(not teammate and outcome == 'loss' and other_outcome == 'win'),
                'winsTogether': int(teammate and outcome == other_outcome == 'win'),
            }
    return relationships


def relationship_summary(contributions, people):
    pairs = {}
    covered = 0
    for row in contributions:
        relationships = row.get('relationships', {})
        if relationships:
            covered += 1
        for pid, counts in relationships.items():
            person = people.get(pid)
            if not person or match_only(person.get('displayName')):
                continue
            aggregate = pairs.setdefault(pid, Counter())
            aggregate.update(counts)
    leaders = {}
    for category, (count_key, matches_key) in CATEGORIES.items():
        candidates = []
        for pid, counts in pairs.items():
            count, matches = counts[count_key], counts[matches_key]
            if count <= 0 or matches <= 0:
                continue
            person = people[pid]
            identity = {key: person[key] for key in ('displayName', 'identityStatus', 'identityBasis') if key in person}
            candidates.append({'playerId': pid, **identity, 'count': count, 'matches': matches,
                               'percentage': 100 * count / matches})
        leaders[category] = {'byCount': None, 'byPercentage': None}
        for variant in ('byCount', 'byPercentage'):
            rows = [row for row in candidates if variant == 'byCount' or row['matches'] >= MINIMUM_MATCHES]
            score = (lambda row: row['count']) if variant == 'byCount' else (lambda row: Fraction(row['count'], row['matches']))
            rows.sort(key=lambda row: (-score(row), -row['matches'], row['playerId']))
            if rows:
                top = rows[0]
                leaders[category][variant] = {**top, 'tiedCount': sum(score(row) == score(top) for row in rows) - 1}
    return {'minimumMatches': MINIMUM_MATCHES, 'coveredMatches': covered, **leaders}


def public_recent(row):
    return {key: value for key, value in row.items() if key not in ('relationships','weaponStats')}
