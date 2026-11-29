"""Explicit operator season rollover and bounded, retryable projection migration."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from splitstats.service import Service
from splitstats.store import AwsStore


def reindex(service, after='', limit=8, apply=False):
    service.available()
    records = sorted((key, value) for key, value in service.store.query('MATCHES#' + service.guild)
                     if key > after and value['match'].get('scope', 'community') == 'community')
    batch = records[:limit]
    if apply:
        for key, _ in batch:
            with service.store.lock(service.guild):
                service.available()
                current = service.store.get('MATCHES#' + service.guild, key)
                service._index(key, current['match'], current['receivedAt'])
    return {'apply': apply, 'matches': len(batch), 'remaining': max(0, len(records) - len(batch)),
            'nextCursor': batch[-1][0] if len(records) > len(batch) else None}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', required=True)
    parser.add_argument('--account-id', required=True)
    parser.add_argument('--region', default='us-west-2')
    parser.add_argument('--stack', default='splitstats')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--after', default='')
    parser.add_argument('--limit', type=int, choices=range(1, 9), default=8)
    parser.add_argument('--start-season')
    parser.add_argument('--label')
    args = parser.parse_args()
    import boto3
    from botocore.config import Config
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    identity = session.client('sts').get_caller_identity()
    if identity['Account'] != args.account_id:
        raise SystemExit('AWS account mismatch.')
    stack = session.client('cloudformation').describe_stacks(StackName=args.stack)['Stacks'][0]
    outputs = {v['OutputKey']: v['OutputValue'] for v in stack['Outputs']}
    params = {v['ParameterKey']: v['ParameterValue'] for v in stack['Parameters']}
    config = Config(connect_timeout=2, read_timeout=5, retries={'total_max_attempts': 2})
    store = AwsStore(session.resource('dynamodb', config=config).Table(outputs['StateTableName']),
                     outputs['ArchiveBucketName'], session.client('s3', config=config))
    service = Service(store, params['GuildId'])
    service.enabled = params.get('StatisticsEnabled') == 'true'
    service.initial_paused = params.get('StatisticsPaused') == 'true'
    if args.start_season:
        if not args.label:
            raise SystemExit('Provide --label for the new season.')
        body = {'id': args.start_season, 'label': args.label}
        result = service.start_season(body, identity['Arn']) if args.apply else {'apply': False, 'proposed': body, **service.seasons()}
    else:
        result = reindex(service, args.after, args.limit, args.apply)
    print(json.dumps(result, indent=2))
