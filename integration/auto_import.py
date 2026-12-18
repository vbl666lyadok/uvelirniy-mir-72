"""Automatic, locked full-snapshot publication with durable recovery and model memory.

The receiver queues completed snapshots. A timer/worker runs this command on the
host; neither the browser nor the developer laptop participates in production.
"""
import argparse
from contextlib import contextmanager, ExitStack
from datetime import datetime
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import time
from .auto_models import automatic_registry
from .publish_catalog import make_plan, publish
from .catalog_media import PhotoInfo, open_delivery, prepare_media
from .exchange.server import atomic_json, private_path, Store

ROOT=Path(__file__).resolve().parents[1]

@contextmanager
def locked(directory):
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (directory/'publication.lock').open('a') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        yield


def stamp(value):
    if not value: raise ValueError('Snapshot timestamp is required')
    return datetime.fromisoformat(value).isoformat()


def policy_digest():
    policy = hashlib.sha256()
    for name in ('auto_models.py', 'catalog_duplicates.py', 'model_groups.py', 'catalog_parts.py',
                 'publish_catalog.py', 'catalog_media.py', 'auto_import.py'):
        policy.update((ROOT/'integration'/name).read_bytes())
    return policy.hexdigest()


def run_snapshot(source, preview, state_dir, photo_fallback=None, media_archive=None):
    source=Path(source).resolve();preview=Path(preview).resolve();state_dir=private_path(state_dir)
    with locked(state_dir):
        state_path=state_dir/'state.json'
        state=json.loads(state_path.read_text()) if state_path.exists() else {}
        pending=state_dir/'pending.json'
        # Roll forward an interrupted atomic publication before accepting new data.
        if pending.exists():
            transaction=json.loads(pending.read_text())
            publish(transaction['plan'],preview)
            atomic_json(state_path,transaction['state'])
            atomic_json(state_dir/'latest-plan.json',transaction['plan'])
            state=transaction['state'];pending.unlink()
        with ExitStack() as stack:
            xml, media = stack.enter_context(open_delivery(source, state_dir))
            archive_media = stack.enter_context(open_delivery(media_archive, state_dir))[1] if media_archive else None
            raw = make_plan(xml)
            date = stamp(raw['meta']['date'])
            if state.get('catalogId', raw['meta']['catalogId']) != raw['meta']['catalogId']:
                raise ValueError('Catalog identity changed')
            if state.get('snapshotDate') and date < state['snapshotDate']:
                raise ValueError('Stale snapshot refused')
            cached = state.get('photoMap', {})
            mapping, hashes, warnings = prepare_media(raw, media, preview, cached, photo_fallback, archive_media)
        # Content, including photos, decides equality. 1C can rewrite an older
        # part without changing its generation time or the number of records.
        fingerprint = hashlib.sha256(json.dumps(
            [raw['meta']['hashes'], mapping], sort_keys=True).encode()).hexdigest()
        policy_fingerprint = policy_digest()
        if ((preview/'data.js').is_file() and state.get('fingerprint') == fingerprint
                and state.get('policyFingerprint') == policy_fingerprint):
            return {'status': 'unchanged', **state['summary']}
        registry = state.get('registry')
        if registry is None:
            registry = json.loads((ROOT/'integration/model-groups.json').read_text())
        photo_info=PhotoInfo(preview,state_dir/'photo-info.json')
        plan,registry,report=automatic_registry(raw,registry,hashes,photo_info)
        photo_info.save()
        report['mediaWarnings'] = warnings
        report['omittedOffers'] = raw['omittedOffers']
        before={o['id']:{k:v for k,v in o.items() if k!='modelId'} for o in raw['offers']}
        after={o['id']:{k:v for k,v in o.items() if k!='modelId'} for o in plan['offers']}
        if before!=after:raise ValueError('Offer conservation check failed')
        summary={'cards':len(plan['products']),'offers':len(plan['offers']),
                 'omittedOffers':len(raw['omittedOffers']),'mediaWarnings':len(warnings),
                 'inStock':plan['meta']['inStock'],'date':date}
        next_state=dict(catalogId=raw['meta']['catalogId'],snapshotDate=date,fingerprint=fingerprint,policyFingerprint=policy_fingerprint,registry=registry,
                        photoMap={**cached,**mapping},summary=summary)
        # A fsynced recovery record commits the intent. Publication is a single atomic
        # data.js replacement. Restart completes the state update if interrupted.
        atomic_json(state_dir/'reports'/f'{fingerprint}-{policy_fingerprint[:12]}.json',report)
        if (preview/'data.js').exists():
            backup=state_dir/'backups'/f'{fingerprint}-previous.js'
            backup.parent.mkdir(parents=True,exist_ok=True)
            if not backup.exists(): shutil.copyfile(preview/'data.js',backup)
        atomic_json(pending,{'plan':plan,'state':next_state})
        publish(plan,preview)
        atomic_json(state_path,next_state)
        atomic_json(state_dir/'latest-plan.json',plan)
        pending.unlink()
        return {'status':'published',**summary}


def process_queue(receiver,preview,state_dir):
    store=Store(receiver)
    with locked(private_path(state_dir)/'worker'):
        with store.connect() as db:
            jobs=db.execute("SELECT * FROM publication_jobs WHERE status IN ('queued','running') ORDER BY created").fetchall()
        results=[]
        for job in jobs:
            with store.connect() as db:db.execute("UPDATE publication_jobs SET status='running' WHERE session_id=?",(job['session_id'],))
            try:
                result=run_snapshot(store.root/'uploads'/job['session_id'],preview,state_dir)
                status='published'
            except OSError as error:
                result={'error':str(error)};status='queued'
            except Exception as error:
                result={'error':str(error)};status='failed'
            with store.connect() as db:
                db.execute('UPDATE publication_jobs SET status=?,result=? WHERE session_id=?',
                           (status,json.dumps(result,ensure_ascii=False),job['session_id']))
            results.append({'session':job['session_id'],'status':status,**result})
        return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--watch',action='store_true',help='Run local queue worker continuously, every 30 seconds')
    p.add_argument('--receiver',type=Path,default=Path('.local/1c-exchange'))
    p.add_argument('--preview',type=Path,default=ROOT/'preview')
    p.add_argument('--state',type=Path,default=ROOT/'.local/auto-catalog')
    p.add_argument('--photo-fallback',type=Path,help='Explicit initial migration from existing local photo archive')
    args=p.parse_args()
    if args.watch:
        if args.source:p.error('--watch cannot be combined with --source')
        while True:
            try:
                result=process_queue(args.receiver,args.preview,args.state)
                if result:print(json.dumps(result,ensure_ascii=False),flush=True)
            except Exception as error:
                print(json.dumps({'workerError':str(error)},ensure_ascii=False),flush=True)
            time.sleep(30)
    if args.source:
        result=run_snapshot(args.source,args.preview,args.state,args.photo_fallback)
    else: result=process_queue(args.receiver,args.preview,args.state)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
