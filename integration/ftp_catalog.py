"""Poll the shop's FTP from the host. Publish only completed CommerceML deliveries."""
import argparse
from contextlib import closing, contextmanager, nullcontext
from datetime import datetime, timezone
from ftplib import FTP, error_perm, error_temp
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile, BadZipFile

from .auto_import import ROOT, locked, policy_digest, run_snapshot
from .catalog_parts import PART, series
from .catalog_media import MAX_IMAGE, open_delivery
from .exchange.parser import MAX_XML, safe_name
from .exchange.server import atomic_json, private_path
from .publish_catalog import make_plan, read_xml


class CatalogFTP(FTP):
    def __init__(self, settings):
        super().__init__(timeout=60)
        self.settings = settings

    def reconnect(self):
        self.close()
        self.connect(self.settings['host'], int(self.settings.get('port', 21)))
        self.login(self.settings['username'], self.settings['password'])


class IncompleteTransfer(ValueError):
    pass


def metadata(ftp, name):
    ftp.voidcmd('TYPE I')
    size = ftp.size(name)
    modified = ftp.sendcmd('MDTM ' + name)
    if not size or not modified.startswith('213 '):
        raise ValueError('Incomplete FTP file: ' + name)
    return [size, modified[4:]]


def optional_metadata(ftp, name):
    try:
        return metadata(ftp, name)
    except error_perm as exc:
        if str(exc).startswith('550'):
            return None
        raise


def inventory(ftp, remote):
    lines = []
    try:
        ftp.cwd(remote)
        ftp.retrlines('LIST', lines.append)
    except error_perm as exc:
        if str(exc).startswith('550'):
            return {}
        raise
    names = {line.rsplit(maxsplit=1)[-1] for line in lines if line.strip()}
    paths = [Path(name) for name in names if PART.fullmatch(name)]
    if paths:
        series(paths)
        return {p.name: metadata(ftp, remote + '/' + p.name) for p in sorted(paths)}
    # This FTP sometimes returns a successful, empty LIST. File metadata uses
    # the control connection and still reports the numbered export reliably.
    found = {}
    for kind in ('import', 'offers'):
        number = 1
        while True:
            name = f'{kind}0_{number}.xml'
            tag = optional_metadata(ftp, remote + '/' + name)
            if tag is None:
                if number == 1:
                    name = kind + '.xml'
                    tag = optional_metadata(ftp, remote + '/' + name)
                    if tag:
                        found[name] = tag
                break
            found[name] = tag
            number += 1
    if found:
        series(Path(name) for name in found)
    return found


def retrieve(ftp, remote, target, tag, limit, resume=False):
    # The shop's FTP intermittently sends a 226 response with an empty data
    # stream on a reused session. Serialize transfers and reopen for each file.
    for attempt in range(3):
        try:
            if isinstance(ftp, CatalogFTP):
                ftp.reconnect()
            return retrieve_once(ftp, remote, target, tag, limit, resume)
        except (IncompleteTransfer, EOFError, ConnectionError, TimeoutError, error_temp):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def retrieve_once(ftp, remote, target, tag, limit, resume):
    if not 0 < tag[0] <= limit:
        raise ValueError('Size exceeds transfer limit: ' + remote)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + '.part')
    offset = partial.stat().st_size if resume and partial.exists() else 0
    if offset > tag[0]:
        offset = 0
    with partial.open('ab' if offset else 'wb') as output:
        def write(block):
            if output.tell() + len(block) > tag[0]:
                raise ValueError('FTP file grew during transfer: ' + remote)
            output.write(block)
        if offset < tag[0]:
            try:
                ftp.retrbinary('RETR ' + remote, write, blocksize=65536, rest=offset or None)
            except error_perm:
                if offset:
                    partial.unlink(missing_ok=True)
                raise
    if partial.stat().st_size != tag[0]:
        raise IncompleteTransfer('Incomplete FTP file: ' + remote)
    if metadata(ftp, remote) != tag:
        raise ValueError('FTP file changed during transfer: ' + remote)
    partial.replace(target)


def archive_cache(ftp, remote, tag, cache):
    if not tag:
        return None
    key = sha256(json.dumps(tag).encode()).hexdigest()
    target = cache / ('archive-' + key + '.zip')
    if not target.exists():
        retrieve(ftp, remote, target, tag, 128 * 1024**3, resume=True)
    try:
        with ZipFile(target):
            pass
    except BadZipFile:
        target.unlink(missing_ok=True)
        raise
    return target


@contextmanager
def cached_delivery(archive, cache):
    try:
        with open_delivery(archive, cache) as delivery:
            yield delivery
    except BadZipFile:
        # Reacquire a damaged transport copy even if only an XML or an image
        # member fails CRC after the central directory was read successfully.
        archive.unlink(missing_ok=True)
        raise


def complete_loose_series(xml, archive_xml, batch_size):
    """A short terminal 1C batch or an authoritative archive confirms each tail.
    The producer writes numbered parts in order. A full last batch alone cannot
    distinguish an exact multiple from an interrupted export.
    """
    batches = series(xml.glob('*.xml'))
    for kind, paths in batches.items():
        row = 'Каталог/Товары/Товар' if kind == 'import' else 'ПакетПредложений/Предложения/Предложение'
        tail = paths[-1]
        if archive_xml:
            references = series(archive_xml.glob('*.xml'))[kind]
            if [p.name for p in references] == [p.name for p in paths] and references[-1].read_bytes() == tail.read_bytes():
                continue
        counts = [len(read_xml(path).findall(row)) for path in paths]
        if any(n != batch_size for n in counts[:-1]) or counts[-1] >= batch_size:
            raise ValueError('Waiting for a confirmed final ' + kind + ' part')



def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def sync(ftp, credentials, preview, state, cache):
    remote = credentials.get('directory', '/webdata').rstrip('/')
    archive_path = credentials.get('archive', '/webdata.zip')
    settings = cache/'last-success.json'
    last = json.loads(settings.read_text()) if settings.exists() else {}
    archive_tag = optional_metadata(ftp, archive_path)
    manifest = inventory(ftp, remote)
    if not manifest and (not archive_tag or (last.get('files') and last.get('archive') == archive_tag)):
        raise ValueError('Waiting for the FTP catalog directory to become readable')
    state_file = state/'state.json'
    active = json.loads(state_file.read_text()) if state_file.is_file() else {}
    force = time.time() - last.get('verified', 0) >= 86400
    # The next attempt always retries an interrupted or rejected delivery.
    retry_media = bool(last.get('summary', {}).get('mediaWarnings'))
    if (not force and not retry_media and manifest == last.get('files') and archive_tag == last.get('archive')
            and active.get('fingerprint') == last.get('fingerprint') and active.get('policyFingerprint') == policy_digest()
            and (preview/'data.js').is_file() and not (state/'pending.json').exists()):
        return {'status': 'unchanged', **last['summary']}
    archive = archive_cache(ftp, archive_path, archive_tag, cache)
    with TemporaryDirectory(dir=cache) as staging, (
        cached_delivery(archive, cache) if archive else nullcontext((None, None))
    ) as (archive_xml, archive_media):
        xml = Path(staging)
        for name, tag in manifest.items():
            local = cache/'xml'/name
            marker = local.with_suffix('.tag.json')
            recent = marker.exists() and time.time() - marker.stat().st_mtime < 86400
            if not recent or json.loads(marker.read_text()) != tag or not local.is_file() or local.stat().st_size != tag[0]:
                # Invalidate before replacing the file. A crash between the two
                # atomic writes forces a refetch on the next run.
                marker.unlink(missing_ok=True)
                retrieve(ftp, remote+'/'+name, local, tag, MAX_XML)
                atomic_json(marker, tag)
            os.link(local, xml/name)
        parts = series(xml.glob('*.xml')) if manifest else {}
        # 1C can leave higher-numbered tails of the previous, larger export on
        # FTP. Drop only a contiguous suffix that is strictly older than part 1.
        for paths in parts.values():
            generation = read_xml(paths[0]).get('ДатаФормирования')
            if not generation:
                raise ValueError('Missing generation timestamp')
            old_tail = False
            for path in paths[1:]:
                part_date = read_xml(path).get('ДатаФормирования', '')
                if part_date and part_date < generation:
                    old_tail = True
                    path.unlink()
                elif old_tail or part_date != generation:
                    raise ValueError('Waiting for a consistent generation in ' + path.name)

        hashes = {p.name: hash_file(p) for p in xml.glob('*.xml')}
        archive_hashes = {p.name: hash_file(p) for p in archive_xml.glob('*.xml')} if archive_xml else {}
        identical = hashes == archive_hashes
        archive_newer = bool(archive_xml and parts and
            read_xml(series(archive_xml.glob('*.xml'))['import'][0]).get('ДатаФормирования', '') >
            read_xml(parts['import'][0]).get('ДатаФормирования', ''))
        use_archive = not manifest or identical or archive_newer
        # A complete archive can precede loose files. Reconcile images reported
        # missing by its previous pass if the producer delivers them afterwards.
        retry_names = set()
        if retry_media and active.get('fingerprint') and manifest and not archive_newer:
            report_file = state/'reports'/(active['fingerprint']+'-'+active['policyFingerprint'][:12]+'.json')
            if report_file.exists():
                retry_names = {w['file'] for w in json.loads(report_file.read_text())['mediaWarnings']}
            if retry_names:
                use_archive = False
        if not use_archive:
            complete_loose_series(xml, archive_xml, int(credentials.get('batch_size', 500)))
            plan = make_plan(xml)
            changed_photos = set(retry_names)
            for path in xml.glob('import*.xml'):
                if hashes[path.name] != archive_hashes.get(path.name):
                    changed_photos.update(e.text.strip() for e in read_xml(path).iter('Картинка') if e.text and e.text.strip())
            for name in plan['images']:
                if archive_media and name in archive_media.entries and name not in changed_photos:
                    continue
                safe_name(name)
                tag = optional_metadata(ftp, remote+'/'+name)
                if tag:
                    photo = cache/'photo'/name
                    marker = photo.with_suffix(photo.suffix+'.json')
                    if not marker.exists() or json.loads(marker.read_text()) != tag or not photo.is_file():
                        marker.unlink(missing_ok=True)
                        retrieve(ftp, remote+'/'+name, photo, tag, MAX_IMAGE)
                        atomic_json(marker, tag)
                    dest = xml/name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    os.link(photo, dest)
            del plan
        if inventory(ftp, remote) != manifest or optional_metadata(ftp, archive_path) != archive_tag:
            raise ValueError('FTP changed during staging; retrying next cycle')
        source = archive if use_archive else xml
        result = run_snapshot(source, preview, state, media_archive=None if use_archive else archive)
    summary = {k: v for k, v in result.items() if k != 'status'}
    atomic_json(settings, {'files': manifest, 'archive': archive_tag, 'summary': summary,
                           'fingerprint': json.loads(state_file.read_text())['fingerprint'],
                           'verified': time.time() if force else last.get('verified', 0)})
    # Keep the current archive for loose photo updates. Prune only transport
    # caches created by this service, after publication has succeeded.
    for old in cache.glob('archive-*.zip*'):
        if old != archive:
            old.unlink()
    return result


def once(config, preview, state, cache):
    credentials = json.loads(private_path(config).read_text())
    with locked(cache):
        for attempt in range(3):
            try:
                with closing(CatalogFTP(credentials)) as ftp:
                    ftp.reconnect()
                    return sync(ftp, credentials, preview, state, cache)
            except (IncompleteTransfer, EOFError, ConnectionError, TimeoutError, error_temp):
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)



def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', type=Path, default=ROOT/'.local/ftp-source.json')
    p.add_argument('--preview', type=Path, default=ROOT/'preview')
    p.add_argument('--state', type=Path, default=ROOT/'.local/auto-catalog')
    p.add_argument('--cache', type=Path, default=ROOT/'.local/catalog-ftp')
    args = p.parse_args()
    os.umask(0o077)
    cache = private_path(args.cache)
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        result = once(args.config, args.preview, private_path(args.state), cache)
    except Exception as exc:
        result = {'status': 'failed', 'error': str(exc)}
    result['checkedAt'] = datetime.now(timezone.utc).isoformat()
    atomic_json(cache/'status.json', result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    if result['status'] == 'failed':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
