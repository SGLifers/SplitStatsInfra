"""Explicit bounded refresh of derived public profile fields; no match replay."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from splitstats.service import Service
from splitstats.store import AwsStore

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--profile',required=True);p.add_argument('--account-id',required=True)
    p.add_argument('--region',default='us-west-2');p.add_argument('--stack',default='splitstats')
    p.add_argument('--scope',default='community');p.add_argument('--after',default='')
    p.add_argument('--limit',type=int,default=20);p.add_argument('--apply',action='store_true')
    p.add_argument('--backup-dir',type=Path)
    p.add_argument('--board',action='store_true',help='Refresh calculated leaderboard rows after refreshing all profiles in this scope.')
    p.add_argument('--calculation',action='append',help='Refresh only named calculated inputs, preserving other summaries.')
    args=p.parse_args()
    if args.apply and not args.backup_dir:p.error('--apply requires --backup-dir')
    import boto3
    session=boto3.Session(profile_name=args.profile,region_name=args.region)
    if session.client('sts').get_caller_identity()['Account']!=args.account_id:raise SystemExit('AWS account mismatch.')
    stack=session.client('cloudformation').describe_stacks(StackName=args.stack)['Stacks'][0]
    outputs={v['OutputKey']:v['OutputValue']for v in stack['Outputs']}
    params={v['ParameterKey']:v['ParameterValue']for v in stack['Parameters']}
    store=AwsStore(session.resource('dynamodb').Table(outputs['StateTableName']),outputs['ArchiveBucketName'],session.client('s3'))
    service=Service(store,params['GuildId']);service.enabled=params.get('StatisticsEnabled')=='true';service.initial_paused=params.get('StatisticsPaused')=='true'
    def backup(pid,scope,old):
        args.backup_dir.mkdir(parents=True,exist_ok=True)
        path=args.backup_dir/(pid+'-'+scope.replace('#','-')+'.json')
        if not path.exists():path.write_text(json.dumps({'playerId':pid,'scope':scope,'before':old},ensure_ascii=False),encoding='utf-8')
    def board_backup(scope,ref,old):
        args.backup_dir.mkdir(parents=True,exist_ok=True)
        path=args.backup_dir/('board-'+scope.replace('#','-').replace('~','_')+'.json')
        if not path.exists():path.write_text(json.dumps({'scope':scope,'ref':ref,'before':old},ensure_ascii=False),encoding='utf-8')
    result=service.refresh_calculated_board(args.scope,args.apply,board_backup) if args.board else service.refresh_player_ratios(args.scope,args.after,args.limit,args.apply,backup,args.calculation)
    print(json.dumps(result))
