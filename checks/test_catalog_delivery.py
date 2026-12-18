"""Integration regressions for edited CommerceML parts and unattended FTP retries."""
import io
import json
import tempfile
import unittest
from ftplib import error_perm
from pathlib import Path
from zipfile import ZipFile
from PIL import Image
from checks.test_catalog_publish import PublicationTests
from integration.auto_import import run_snapshot
from integration.exchange.server import Store
from integration.ftp_catalog import sync
from integration.publish_catalog import MISSING_PHOTO


class MemoryFTP:
    def __init__(self):
        self.files = {}
        self.serial = 0

    def put(self, name, data):
        self.serial += 1
        self.files[name] = (data, str(self.serial))

    def size(self, name):
        if name not in self.files:
            raise error_perm('550 File not found')
        return len(self.files[name][0])

    def voidcmd(self, cmd):
        return '200 OK'

    def sendcmd(self, cmd):
        return '213 ' + self.files[cmd.split(' ', 1)[1]][1]

    def cwd(self, path):
        self.directory = path

    def retrlines(self, cmd, collect):
        prefix = self.directory.rstrip('/') + '/'
        for name in self.files:
            if name.startswith(prefix) and '/' not in name[len(prefix):]:
                collect('-rw-r--r-- 1 ftp ftp 123 Nov 21 10:30 ' + name[len(prefix):])

    def retrbinary(self, cmd, write, blocksize, rest=None):
        write(self.files[cmd.split(' ', 1)[1]][0][rest or 0:])


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root/'import'
        self.preview = self.root/'preview'
        self.state = self.root/'state'
        self.cache = self.root/'cache'
        for path in (self.source, self.preview, self.cache):
            path.mkdir()
        (self.preview/'assets').mkdir()
        self.ftp = MemoryFTP()
        fixture = PublicationTests()
        fixture.setUp()
        self.addCleanup(fixture.tmp.cleanup)
        self.catalog = fixture.catalog
        self.offers = fixture.offers.replace('<КоммерческаяИнформация>', '<КоммерческаяИнформация ДатаФормирования="2026-11-13">')
        im = io.BytesIO()
        Image.new('RGB', (8,8), 'white').save(im, format='PNG')
        self.picture = im.getvalue()
        (self.preview/MISSING_PHOTO).write_bytes(self.picture)
        self.write('import_files/test.jpg', self.picture)
        self.write('import0_1.xml', self.catalog)
        self.write('offers0_1.xml', self.offers)
        self.more()

    def write(self, name, data):
        path = self.source/name
        path.parent.mkdir(exist_ok=True, parents=True)
        b = data.encode() if isinstance(data, str) else data
        path.write_bytes(b)
        self.ftp.put('/webdata/'+name, b)

    def more(self, number=2):
        sid = 'ring-' + str(number)
        catalog = self.catalog.replace('fixture-ring-1', sid).replace('fixture-missing-offer', sid+'-other')
        self.write(f'import0_{number}.xml', catalog.replace('"false"', '"true"'))
        self.write(f'offers0_{number}.xml', self.offers.replace('fixture-ring-1',sid).replace('"false"','"true"'))

    def snapshot(self):
        return run_snapshot(self.source, self.preview, self.state)

    def zip(self):
        buffer = io.BytesIO()
        with ZipFile(buffer, 'w') as z:
            for p in self.source.rglob('*'):
                if p.is_file():
                    z.write(p, 'webdata/'+p.relative_to(self.source).as_posix())
        self.ftp.put('/webdata.zip', buffer.getvalue())

    def poll(self):
        return sync(self.ftp, {}, self.preview, self.state, self.cache)

    def plan(self):
        return json.loads((self.state/'latest-plan.json').read_text())

    def test_correct_earlier_part_same_timestamp_appended_category_and_missing_photo(self):
        self.snapshot()
        self.more(3)
        file = self.source/'import0_3.xml'
        self.write(file.name, file.read_text().replace('<Картинка>import_files/test.jpg</Картинка>', '')
                   .replace('<Наименование>Кольцо</Наименование>', '<Наименование>Серьги</Наименование>'))
        self.write('offers0_1.xml', self.offers.replace('12345.50','12000.00'))
        self.assertEqual(self.snapshot()['offers'], 3)
        p = self.plan()
        self.assertEqual({o['id']:o['price'] for o in p['offers']}['fixture-ring-1'],12000)
        e = next(item for item in p['products'] if item['sourceId']=='ring-3')
        self.assertEqual((e['img'],e['c']), (MISSING_PHOTO,'Серьги'))
        self.assertEqual(self.snapshot()['status'], 'unchanged')
        prev = (self.preview/'data.js').read_bytes()
        (self.source/'import0_2.xml').unlink()
        with self.assertRaisesRegex(ValueError, 'Missing'):
            self.snapshot()
        self.assertEqual((self.preview/'data.js').read_bytes(), prev)

    def test_one_invalid_offer_and_explicit_removal(self):
        self.more(3)
        f = self.source/'offers0_2.xml'
        self.write(f.name, f.read_text().replace('RUB','USD'))
        f = self.source/'import0_3.xml'
        self.write(f.name, f.read_text().replace('<Ид>ring-3</Ид>', '<Ид>ring-3</Ид><Статус>Удален</Статус>'))
        r = self.snapshot()
        self.assertEqual((r['offers'], r['omittedOffers']), (1,1))

    def test_receiver_waits_for_completion_on_numbered_files(self):
        store = Store(self.root/'receiver', production=True)
        session = store.session(store.create_session())
        store.initialize(session)
        for number in (1,2):
            for prefix in ('import','offers'):
                name = f'{prefix}0_{number}.xml'
                payload = (self.source/name).read_bytes().replace('<КоммерческаяИнформация'.encode(), '<КоммерческаяИнформация ВерсияСхемы="2.07"'.encode(), 1)
                store.receive(session,name,payload)
                store.import_file(session,name)
                self.assertEqual(store.enqueue(session),'waiting')
        self.assertEqual(store.enqueue(session, required=True),'queued')

    def test_ftp_archive_then_edited_loose_pair_and_recovery(self):
        # An archive certifies its multipart tails independently of batch length.
        self.zip()
        self.assertEqual(self.poll()['offers'],2)
        self.assertEqual(self.poll()['status'],'unchanged')
        # Simulate the next complete generation (one short part per family).
        for name in ['import0_2.xml','offers0_2.xml']:
            del self.ftp.files['/webdata/'+name]
        self.write('import0_1.xml',self.catalog.replace('11-13','11-14'))
        self.write('offers0_1.xml',self.offers.replace('11-13','11-14').replace('12345.50','9555'))
        self.assertEqual(self.poll()['offers'],1)
        self.assertEqual(self.plan()['offers'][0]['price'],9555)
        before = (self.preview/'data.js').read_bytes()
        self.write('offers0_1.xml', '<broken')
        with self.assertRaises(Exception):
            self.poll()
        self.assertEqual((self.preview/'data.js').read_bytes(), before)
        self.write('offers0_1.xml',self.offers.replace('11-13','11-14').replace('12345.50','10500'))
        self.assertEqual(self.poll()['status'],'published')
        self.assertEqual(self.plan()['offers'][0]['price'],10500)

    def test_archive_only_and_unreliable_empty_listing(self):
        self.zip()
        loose = {k:v for k,v in self.ftp.files.items() if k.startswith('/webdata/')}
        for k in loose:
            del self.ftp.files[k]
        self.assertEqual(self.poll()['offers'], 2)
        self.ftp.files.update(loose)
        self.poll()
        prev = (self.preview/'data.js').read_bytes()
        for k in loose:
            del self.ftp.files[k]
        with self.assertRaisesRegex(ValueError, 'directory'):
            self.poll()
        self.assertEqual((self.preview/'data.js').read_bytes(), prev)

    def test_photo_only_replacement_changes_fingerprint(self):
        self.snapshot()
        old = self.plan()['products'][0]['img']
        im = io.BytesIO()
        Image.new('RGB', (8,8), 'red').save(im, format='PNG')
        self.write('import_files/test.jpg', im.getvalue())
        self.assertEqual(self.snapshot()['status'],'published')
        self.assertNotEqual(self.plan()['products'][0]['img'],old)
        self.assertTrue((self.preview/old).is_file())
