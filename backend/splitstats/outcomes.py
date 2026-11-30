"""Public match results derived from authoritative outcomes, never XP or kills."""
import re

TEAM = re.compile(r'Team_([0-9]{1,2})$')


def round_results(match):
    names = match.get('scoreboardTeamNames', {})
    results = []
    for round_ in match.get('rounds', []):
        winners = round_.get('winners', [])
        team = bool(winners) and all(TEAM.fullmatch(w) for w in winners)
        if not winners:
            team = match.get('scoreboardIsFreeForAll') is not True
        kind = 'team' if team else 'player'
        scores = {}
        conflicts = set()
        for row in round_.get('scores', []):
            if row['kind'] != kind:
                continue
            key = row['label']
            if key in scores and scores[key] != row['value']:
                conflicts.add(key)
            scores[key] = row['value']
        ordered = sorted(scores, key=lambda key: (int(TEAM.fullmatch(key).group(1)) if TEAM.fullmatch(key) else 100, key))
        draw = round_.get('outcome') == 'Experience.Outcome.Draw'
        known = not team or all(names.get(w) for w in winners)
        winner = ' / '.join(dict.fromkeys(names[w] if team else w for w in winners)) if winners and known and not draw else None
        results.append({'ordinal':round_['ordinal'], 'winner':winner, 'winnerKind':kind, 'draw':draw,
                        'endedReason':round_.get('reason'), 'scoreKind':'round_points',
                        'scores':[] if conflicts else [{'name':names.get(key) if team else key,'value':scores[key]} for key in ordered]})
    return results


def match_result(match):
    result = {'scores': [], 'scoreKind': None, 'winner': None, 'winnerKind': None,
              'draw': False, 'endedReason': None}
    rounds = match.get('rounds', [])
    if not match.get('eligible') or not rounds:
        return result
    if len(rounds) > 1:
        result['rounds'] = round_results(match)
    last = rounds[-1]
    result['endedReason'] = last.get('reason') or None
    result['draw'] = last.get('outcome') == 'Experience.Outcome.Draw'
    names = match.get('scoreboardTeamNames', {})
    winners = last.get('winners', [])

    def scores(kind):
        values = {}
        for row in last.get('scores', []):
            if row['kind'] != kind:
                continue
            key = row['label']
            if key in values and values[key] != row['value']:
                return None
            values[key] = row['value']
        return values

    family = match.get('modeFamily', match['mode']['family'])
    if family == 'takedown' and len(rounds) > 1:
        totals = {}
        teams = None
        for ordinal, round_ in enumerate(rounds, 1):
            team_scores = [s for s in round_.get('scores', []) if s['kind'] == 'team']
            round_teams = {s['label'] for s in team_scores}
            if (round_.get('ordinal') != ordinal or len(round_teams) < 2
                    or any(not TEAM.fullmatch(t) for t in round_teams)
                    or teams is not None and teams != round_teams):
                return result
            teams = round_teams
            for team in teams:
                totals.setdefault(team, 0)
            if round_['outcome'] == 'Experience.Outcome.Winner':
                if len(round_.get('winners', [])) != 1 or round_['winners'][0] not in teams:
                    return result
                # Round points are unrelated to the series score. Only the
                # explicit authoritative round outcome awards a round win.
                totals[round_['winners'][0]] += 1
            elif round_['outcome'] != 'Experience.Outcome.Draw' or round_.get('winners'):
                return result
        values = totals
        maximum = max(values.values(), default=0)
        winners = [team for team, value in values.items() if value == maximum] if maximum else []
        if len(winners) != 1:
            winners = []
        result['scoreKind'] = 'round_wins'
    elif len(rounds) == 1:
        # A player's explicit outcome label takes precedence over unrelated team
        # aggregates left in an FFA score dump.
        player_winners = winners and all(not TEAM.fullmatch(w) for w in winners)
        if family == 'ffa' or match.get('scoreboardIsFreeForAll') is True or player_winners:
            values = scores('player')
            result['winnerKind'] = 'player'
            if player_winners and not result['draw']:
                result['winner'] = ' / '.join(dict.fromkeys(winners))
            if result['winner'] and values is not None and all(w in values for w in winners):
                amounts = {values[w] for w in winners}
                if len(amounts) == 1:
                    result['scores'] = [{'name': result['winner'], 'value': amounts.pop()}]
                    result['scoreKind'] = 'winner_points'
            return result
        values = scores('team')
        result['scoreKind'] = 'team_points'
    else:
        # Other multi-round formats need their own verified aggregation rules.
        return result
    if values is not None:
        values = {key:value for key,value in values.items() if TEAM.fullmatch(key)}
        result['scores'] = [{'name':names.get(key), 'value':value}
                            for key,value in sorted(values.items(),key=lambda item:int(TEAM.fullmatch(item[0]).group(1)))]
    result['winnerKind'] = 'team'
    if not result['draw'] and winners and all(TEAM.fullmatch(w) and names.get(w) for w in winners):
        result['winner'] = ' / '.join(dict.fromkeys(names[w] for w in winners))
    return result
