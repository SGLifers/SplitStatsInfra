"""Player win/loss evidence uses native team mapping or a unique original FFA name."""
from .outcomes import match_result


def player_outcome(match, participant):
    if not match.get('eligible') or participant.get('isBot') is True:
        return None
    result = match_result(match)
    # A supported completed draw is a known non-win, including team ties.
    if result['draw']:
        if len(match.get('rounds', [])) == 1:
            return 'draw'
        scores = [row['value'] for row in result['scores']]
        if result['scoreKind'] == 'round_wins' and scores and scores.count(max(scores)) > 1:
            return 'draw'
        return None
    winner = result['winner']
    if not winner:
        return None
    if result['winnerKind'] == 'player':
        name = participant['displayName']
        names = [p['displayName'] for p in match['participants']]
        winners = match['rounds'][-1].get('winners', [])
        if participant.get('ambiguousName') or names.count(name) != 1 or len(winners) != 1:
            return None
        return 'win' if name == winners[0] else 'loss'
    if result['winnerKind'] == 'team':
        names = list(match.get('scoreboardTeamNames', {}).values())
        team = participant.get('team')
        # Native team names are joined from actual gameTeamId, never teamIndex.
        if 'teamIndex' not in participant or not team or names.count(team) != 1 or names.count(winner) != 1:
            return None
        return 'win' if team == winner else 'loss'
    return None
