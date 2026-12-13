"""Bounded, weapon-only enrichment from retained validated observations."""
import copy
from contextlib import nullcontext
from .model import canonical, consolidate, digest, require, timestamp
from .weapons import summarize
from .player_views import playlist


def without_weapons(match):
    result = copy.deepcopy(match)
    for p in result.get('participants', []):
        p.pop('weaponStats', None)
    return result


def refresh(service, after='', limit=2, apply=False, backup=None):
    service.available()
    require(type(limit) is int and 1 <= limit <= 5, 'Invalid weapon refresh batch size.')
    require(not apply or callable(backup), 'A weapon refresh backup callback is required.')
    report = {'apply':apply, 'visited':0, 'changedMatches':0, 'changedDocuments':0, 'skipped':[], 'nextCursor':''}
    with service.store.lock(service.guild) if apply else nullcontext():
        service.available()
        records, cursor = service.store.query_page('MATCHES#'+service.guild, after, limit)
        report['nextCursor'] = cursor
        for mid, record in records:
            report['visited'] += 1
            old = record['match']
            if not old.get('eligible'):
                continue
            observations = [v for _,v in service.store.query('MATCHOBS#'+service.guild+'#'+mid)]
            candidate = consolidate(observations) if observations else None
            if not candidate or canonical(without_weapons(candidate)) != canonical(without_weapons(old)):
                report['skipped'].append({'matchId':mid, 'reason':'Retained observations differ outside weapon statistics.'})
                continue
            when = timestamp(old.get('endedAt')) if old.get('clockStatus')=='verified' and old.get('endedAt') else record['receivedAt']
            by_id, by_name = {}, {}
            for p in candidate['participants']:
                if p.get('isBot') is True or 'weaponStats' not in p:
                    continue
                pid = service._projection_key(p, when, mid, old.get('scope','community'))
                if pid:
                    by_id[pid] = None if pid in by_id else p['weaponStats']
                name = (p['displayName'], p.get('teamIndex'))
                by_name[name] = None if name in by_name else p['weaponStats']
            plans = []
            def plan(pk, sk, prior, updated):
                if prior != updated:
                    plans.append((pk, sk, prior, updated))
            plan('MATCHES#'+service.guild, mid, record, {**record, 'match':candidate})
            for pid in record.get('indexedPlayers', []):
                weapons = by_id.get(pid)
                if weapons is None:
                    continue
                for scope in record.get('indexedScopes', []):
                    pk = 'CONTRIB#'+service.guild+'#'+pid+'#'+scope
                    prior = service.store.get(pk, mid)
                    if prior:
                        plan(pk, mid, prior, {**prior, 'weaponStats':weapons})
            for scope in record.get('recentScopes', record.get('indexedScopes', [])):
                pk = 'MODEMATCHES#'+service.guild+'#'+scope
                prior = service.store.get(pk, mid)
                if not prior:
                    continue
                updated = copy.deepcopy(prior)
                for p in updated.get('players', []):
                    weapons = by_id.get(p['playerId']) if p.get('playerId') else by_name.get((p['displayName'],p.get('teamIndex')))
                    if weapons is not None:
                        p['weaponStats'] = weapons
                if updated != prior:
                    updated['dataRevision'] = digest([prior.get('dataRevision'),updated['players']])[:20]
                    plan(pk, mid, prior, updated)
            if plans:
                report['changedMatches'] += 1
                report['changedDocuments'] += len(plans)
                if apply:
                    # Save every before-image before the first write; retry is idempotent.
                    for pk,sk,prior,_ in plans:
                        backup(pk,sk,prior)
                    for pk,sk,_,updated in plans:
                        service.store.put(pk,sk,updated)
    return report


def refresh_profiles(service, scope='community', after='', limit=20, apply=False, backup=None):
    """Change only weapon projections; keep totals/ratios/relationships intact."""
    service.available()
    require(type(limit)is int and 1<=limit<=20,'Invalid weapon profile refresh batch size.')
    require(scope=='community' or scope.startswith('season#')and '~'not in scope or service.store.get('PUBLICMODES#'+service.guild,scope), 'Invalid profile scope.')
    require(not apply or callable(backup),'A weapon refresh backup callback is required.')
    changed=0
    with service.store.lock(service.guild) if apply else nullcontext():
        service.available()
        rows,cursor=service.store.query_page('TOTALS#'+service.guild+'#'+scope,after,limit)
        keys=[('PUBLICPLAYER#'+service.guild+'#'+pid,scope)for pid,_ in rows]
        profiles=service.store.get_many(keys)
        for pid,_ in rows:
            pk='PUBLICPLAYER#'+service.guild+'#'+pid
            old=profiles.get((pk,scope))
            if not old:continue
            contributions=[v for _,v in service.store.query('CONTRIB#'+service.guild+'#'+pid+'#'+scope)]
            summary=summarize(contributions)
            if not summary['rows'] and not old.get('weaponStats'):continue
            updated=copy.deepcopy(old);updated['weaponStats']=summary
            for key,segment in updated.get('segments',{}).items():
                segment['weaponStats']=summarize([row for row in contributions if playlist(row)==key])
            if updated==old:continue
            changed+=1
            if apply:
                backup(pk,scope,old)
                updated['dataRevision']=digest([old.get('dataRevision'),summary,updated.get('segments',{})])[:20]
                updated['computedAt']=service.now()
                service.store.put(pk,scope,updated)
    return {'apply':apply,'scope':scope,'visited':len(rows),'changed':changed,'nextCursor':cursor}
