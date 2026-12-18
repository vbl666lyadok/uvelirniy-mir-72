import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
from checks.test_catalog_publish import PublicationTests
from integration.auto_import import run_snapshot, process_queue
from integration.exchange.server import Store

class AutoImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.source=self.root/'source';self.source.mkdir()
        fixture=PublicationTests();fixture.setUp();self.addCleanup(fixture.tmp.cleanup)
        self.catalog=fixture.catalog.replace('<КоммерческаяИнформация ', '<КоммерческаяИнформация ВерсияСхемы="2.07" ')
        self.offers=fixture.offers.replace('<КоммерческаяИнформация>', '<КоммерческаяИнформация ВерсияСхемы="2.07">')
        self.write_xml()
        photo=self.source/'import_files/test.jpg';photo.parent.mkdir()
        Image.new('RGB',(10,10),'white').save(photo)
        self.preview=self.root/'preview';self.preview.mkdir();(self.preview/'data.js').write_text('old catalog')
        self.state=self.root/'state'
    def write_xml(self):
        (self.source/'import.xml').write_text(self.catalog)
        (self.source/'offers.xml').write_text(self.offers)
    def run_import(self): return run_snapshot(self.source,self.preview,self.state)
    def test_publication_repeat_and_persistent_price_update(self):
        result=self.run_import();self.assertEqual(result['status'],'published')
        first=(self.preview/'data.js').read_bytes()
        self.assertEqual(self.run_import()['status'],'unchanged')
        self.assertEqual((self.preview/'data.js').read_bytes(),first)
        self.catalog=self.catalog.replace('2026-11-13','2026-11-14')
        self.offers=self.offers.replace('12345.50','13000.25');self.write_xml()
        self.assertEqual(self.run_import()['status'],'published')
        self.assertIn('13000.25',(self.preview/'data.js').read_text())
        plan=json.loads((self.state/'latest-plan.json').read_text())
        self.assertEqual(plan['offers'][0]['stock'],[0,0,2,0])
        self.assertTrue((self.preview/plan['products'][0]['img']).exists())
    def test_delta_and_stale_snapshot_leave_current_data(self):
        self.run_import();old=(self.preview/'data.js').read_bytes()
        self.catalog=self.catalog.replace('2026-11-13','2026-11-12');self.write_xml()
        with self.assertRaisesRegex(ValueError,'Stale'):self.run_import()
        self.assertEqual((self.preview/'data.js').read_bytes(),old)
        self.catalog=self.catalog.replace('"false"','"true"');self.write_xml()
        with self.assertRaisesRegex(ValueError,'delta'):self.run_import()
        self.assertEqual((self.preview/'data.js').read_bytes(),old)
    def test_invalid_image_no_partial_publication(self):
        (self.source/'import_files/test.jpg').write_bytes(b'broken')
        with self.assertRaises(Exception):self.run_import()
        self.assertEqual((self.preview/'data.js').read_text(),'old catalog')
        self.assertFalse((self.state/'state.json').exists())
    def test_recovery_after_atomic_publication_failure(self):
        with patch('integration.auto_import.publish',side_effect=OSError('crash')):
            with self.assertRaises(OSError):self.run_import()
        self.assertTrue((self.state/'pending.json').exists())
        self.assertEqual(self.run_import()['status'],'unchanged')
        self.assertFalse((self.state/'pending.json').exists())
        self.assertIn('UM_PRODUCTS',(self.preview/'data.js').read_text())
    def test_http_automatic_mode_enqueues_after_last_import(self):
        import base64,io
        from urllib.parse import urlencode
        from integration.exchange.server import App,COOKIE
        password='test-automatic-exchange-password-12345'
        app=App(self.root/'http-receiver','test',password,auto_publish=True)
        def request(mode,token='',name='',data=None):
            env={'REQUEST_METHOD':'POST' if data is not None else 'GET','PATH_INFO':'/1c-exchange',
                 'QUERY_STRING':urlencode({'type':'catalog','mode':mode,'filename':name}),
                 'wsgi.url_scheme':'http','wsgi.input':io.BytesIO(data or b''),
                 'CONTENT_LENGTH':str(len(data or b'')),
                 'HTTP_AUTHORIZATION':'Basic '+base64.b64encode(('test:'+password).encode()).decode(),
                 'HTTP_COOKIE':COOKIE+'='+token}
            return b''.join(app(env,lambda status,headers:None)).decode()
        token=request('checkauth').splitlines()[2];request('init',token)
        for name in ['import_files/test.jpg','import.xml','offers.xml']:
            self.assertEqual(request('file',token,name,(self.source/name).read_bytes()),'success\n')
        self.assertIn('waiting',request('import',token,'import.xml'))
        self.assertIn('queued',request('import',token,'offers.xml'))
        self.assertIn('queued',request('complete',token))
        self.assertEqual(len(app.store.status()['publicationJobs']),1)
        self.assertEqual(process_queue(app.store.root,self.preview,self.state)[0]['status'],'published')

    def test_receiver_seals_complete_pair_and_worker_survives_restart(self):
        receiver=self.root/'receiver';store=Store(receiver,production=True)
        session=store.session(store.create_session());store.initialize(session)
        for name in ['import_files/test.jpg','import.xml','offers.xml']:
            store.receive(session,name,(self.source/name).read_bytes())
        store.import_file(session,'import.xml')
        self.assertEqual(store.enqueue(session),'waiting')
        store.import_file(session,'offers.xml')
        self.assertEqual(store.enqueue(session),'queued')
        self.assertEqual(store.enqueue(session),'queued')
        with self.assertRaisesRegex(ValueError,'закрыт'):store.receive(session,'extra.jpg',b'x')
        result=process_queue(receiver,self.preview,self.state)
        self.assertEqual(result[0]['status'],'published')
        self.assertEqual(process_queue(receiver,self.preview,self.state),[])
        self.assertIn('UM_PRODUCTS',(self.preview/'data.js').read_text())

if __name__=='__main__':unittest.main()
