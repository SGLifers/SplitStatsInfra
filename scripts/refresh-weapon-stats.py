"""Explicit backed-up refresh; no replay, identity edits or numeric-total writes."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from splitstats.service import Service
from splitstats.store import AwsStore
from splitstats.model import digest
from splitstats.weapon_refresh import refresh, refresh_profiles

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--profile',required=True);p.add_argument('--account-id',required=True)
    p.add_argument('--region',default='us-west-2');p.add_argument('--stack',default='splitstats')
    p.add_argument('--after',default='');p.add_argument('--limit',type=int,default=2)
    p.add_argument('--apply',action='store_true');p.add_argument('--backup-dir',type=Path)
    p.add_argument('--profiles',action='store_true');p.add_argument('--scope',default='community')
    args=p.parse_args()
    import boto3
    session=boto3.Session(profile_name=args.profile,region_name=args.region)
    if session.client('sts').get_caller_identity()['Account']!=args.account_id:raise SystemExit('AWS account mismatch')
    stack=session.client('cloudformation').describe_stacks(StackName=args.stack)['Stacks'][0]
    outputs={v['OutputKey']:v['OutputValue']for v in stack['Outputs']}
    parameters={v['ParameterKey']:v['ParameterValue']for v in stack['Parameters']}
    store=AwsStore(session.resource('dynamodb').Table(outputs['StateTableName']),outputs['ArchiveBucketName'],session.client('s3'))
    service=Service(store,parameters['GuildId'])
    service.enabled=parameters.get('StatisticsEnabled')=='true';service.initial_paused=parameters.get('StatisticsPaused')=='true'
    def backup(pk,sk,value):
        if not args.backup_dir:raise ValueError('--backup-dir is required with --apply')
        args.backup_dir.mkdir(parents=True,exist_ok=True)
        path=args.backup_dir/(digest([pk,sk])+'.json')
        if not path.exists():path.write_text(json.dumps({'pk':pk,'sk':sk,'value':value},ensure_ascii=False),encoding='utf-8')
    if args.apply and not args.backup_dir:raise SystemExit('--backup-dir is required with --apply')
    result=refresh_profiles(service,args.scope,args.after,args.limit,args.apply,backup) if args.profiles else refresh(service,args.after,args.limit,args.apply,backup)
    print(json.dumps(result))
