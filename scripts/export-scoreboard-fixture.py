"""Offline C# producer -> backend -> dashboard fixture, using synthetic observations only."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from splitstats.model import digest
from splitstats.service import Service
from splitstats.store import MemoryStore

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--observations', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    queue = []
    service = Service(MemoryStore(), 'fixture-guild', queue.append, clock=lambda: 1795694400)
    def drain():
        while queue:
            service.process(queue.pop(0))
    observations = json.loads(args.observations.read_text(encoding='utf-8'))
    base = next(v for v in observations if v['source'] == 'game_log')
    players = []
    for i, participant in enumerate(base['participants']):
        discord = str(10000 + i)
        service.submit_admin({'action': 'link', 'gameName': participant['displayName'], 'discordId': discord}, 'fixture-admin', 'link-' + discord)
        drain()
        players.append(digest(['fixture-guild', discord])[:32])
    for value in observations:
        service.receive(value, 'fixture-host')
        drain()
    output = {'site-config.json': {'apiUrl': 'https://example.test/'}, 'seasons': service.public('seasons')}
    query = {'season': 'initial'}
    for path in ('metrics', 'modes', 'leaderboards', 'matches'):
        output[path] = service.public(path, query)
    output['medals'] = service.public('medals')
    for player in players:
        for suffix in ('', '/matches'):
            path = 'players/' + player + suffix
            output[path] = service.public(path, query)
    for mode in output['modes']['modes']:
        path = 'modes/' + mode['id'] + '/matches'
        output[path] = service.public(path, query)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Exported synthetic native-scoreboard dashboard fixture.')
