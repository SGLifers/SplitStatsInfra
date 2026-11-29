"""Preview/apply one host-confirmed map label without rewriting match observations."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from splitstats.service import Service
from splitstats.store import AwsStore
from splitstats.model import require

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', required=True)
    parser.add_argument('--account-id', required=True)
    parser.add_argument('--region', default='us-west-2')
    parser.add_argument('--stack', default='splitstats')
    parser.add_argument('--match-id', required=True)
    parser.add_argument('--map-name', required=True)
    parser.add_argument('--expected-map', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    import boto3
    from botocore.config import Config
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    identity = session.client('sts').get_caller_identity()
    if identity['Account'] != args.account_id:
        raise SystemExit('AWS account mismatch.')
    stack = session.client('cloudformation').describe_stacks(StackName=args.stack)['Stacks'][0]
    outputs = {v['OutputKey']:v['OutputValue'] for v in stack['Outputs']}
    params = {v['ParameterKey']:v['ParameterValue'] for v in stack['Parameters']}
    config = Config(connect_timeout=2, read_timeout=5, retries={'total_max_attempts':2})
    store = AwsStore(session.resource('dynamodb',config=config).Table(outputs['StateTableName']),
                     outputs['ArchiveBucketName'],session.client('s3',config=config))
    service = Service(store, params['GuildId'])
    service.enabled = params.get('StatisticsEnabled') == 'true'
    service.initial_paused = params.get('StatisticsPaused') == 'true'
    service.available()
    record = store.get('MATCHES#' + service.guild, args.match_id)
    require(record is not None, 'Match not found.', 404)
    require(record['match'].get('map') == args.expected_map, 'Recorded map changed; review again.', 409)
    result = service.correct_map(args.match_id,args.map_name,args.expected_map,identity['Arn']) if args.apply else {
        'apply':False,'matchId':args.match_id,'mode':record['match']['mode']['family'],
        'sourceMap':record['match'].get('map'),'proposedName':args.map_name,
    }
    print(json.dumps(result,indent=2))
