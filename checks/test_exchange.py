"""Run: .venv-exchange/bin/python -m unittest checks.test_exchange -v"""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.parse import urlencode
from unittest.mock import patch
from wsgiref.simple_server import make_server, WSGIRequestHandler
import zipfile
from integration.exchange.parser import InvalidExchange, parse_xml, safe_name
from integration.exchange.server import App, COOKIE, CHUNK_LIMIT, SERVER_BODY_LIMIT, PUBLIC, Store, RETENTION
from integration.exchange.client import inspect_package, package_files, send_package

FIXTURE = Path(__file__).resolve().parents[1]/'integration/exchange/fixtures'
PASSWORD = 'test-only-password-not-a-real-secret-123'


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.app=App(Path(self.temp.name)/'data','test-user',PASSWORD)
        self.auth='Basic '+base64.b64encode(('test-user:'+PASSWORD).encode()).decode()

    def tearDown(self):
        self.temp.cleanup()

    def call(self,mode=None,token='',name='',data=None,auth=False,path='/1c-exchange',**extra):
        params={'type':'catalog','mode':mode}
        if name:params['filename']=name
        env={'REQUEST_METHOD':'POST' if data is not None else 'GET','PATH_INFO':path,
             'QUERY_STRING':urlencode(params),'wsgi.url_scheme':'http',
             'wsgi.input':io.BytesIO(data or b''),'CONTENT_LENGTH':str(len(data or b'')),
             'HTTP_COOKIE':COOKIE+'='+token if token else '',
             'HTTP_AUTHORIZATION':self.auth if auth else ''}
        env.update(extra);response={}
        def start(status,headers):response.update(status=status,headers=dict(headers))
        response['body']=b''.join(self.app(env,start)).decode()
        return response

    def login(self):
        result=self.call('checkauth',auth=True)
        self.assertEqual(result['status'],'200 OK')
        self.assertTrue(result['body'].startswith('success\n'+COOKIE+'\n'))
        return result['body'].splitlines()[2]

    def initialized(self):
        token=self.login();self.assertIn('zip=no',self.call('init',token)['body']);return token

    def upload(self,token,name='import.xml'):
        data=(FIXTURE/'demo'/name).read_bytes()
        self.assertEqual(self.call('file',token,name,data)['body'],'success\n')

    def test_authentication_and_private_files(self):
        self.assertEqual(self.call('checkauth')['status'],'401 Unauthorized')
        self.assertEqual(self.call('init')['status'],'401 Unauthorized')
        self.assertEqual(self.call(path='/status')['status'],'401 Unauthorized')
        self.assertEqual(self.call(path='/uploads/file.xml')['status'],'404 Not Found')
        self.assertEqual(self.call('checkauth',auth=True,HTTP_AUTHORIZATION='Basic broken')['status'],'401 Unauthorized')
        token=self.login()
        self.assertNotIn(token,json.dumps(self.app.store.status()))
        self.assertTrue(self.call('file',token,'import.xml',b'x')['body'].startswith('failure'))

    def test_split_upload_import_and_retry(self):
        token=self.initialized();data=(FIXTURE/'demo/import.xml').read_bytes()
        for chunk in [data[:135],data[135:]]:
            self.assertEqual(self.call('file',token,'import.xml',chunk)['body'],'success\n')
        self.assertIn('file_limit=',self.call('init',token)['body'])  # init retry must not truncate
        first=self.call('import',token,'import.xml');second=self.call('import',token,'import.xml')
        self.assertEqual(first['body'],second['body']);self.assertTrue(first['body'].startswith('success'))
        reports=list((self.app.store.root/'reports').rglob('*.json'));self.assertEqual(len(reports),1)
        report=json.loads(reports[0].read_text());self.assertEqual(report['counts']['products'],3)
        self.assertFalse(report['published']);self.assertIn('missingImages',report)
        self.assertTrue(self.call('file',token,'import.xml',b'append')['body'].startswith('failure'))

    def test_session_isolation_and_restart(self):
        one=self.initialized();self.upload(one)
        two=self.initialized();self.assertTrue(self.call('import',two,'import.xml')['body'].startswith('failure'))
        self.app=App(self.app.store.root,'test-user',PASSWORD)
        self.assertTrue(self.call('import',one,'import.xml')['body'].startswith('success'))

    def test_expired_session(self):
        token=self.initialized()
        with self.app.store.connect() as db:db.execute('UPDATE sessions SET expires=0')
        self.assertEqual(self.call('init',token)['status'],'401 Unauthorized')

    def test_dangerous_names_and_body_limits(self):
        token=self.initialized()
        for name in ['../escape.xml','/tmp/file.xml','a/../../x.xml','a\\x.xml','x.php','x.svg','%2e%2e/x.xml','a//b.xml','a/./b.xml','c:x.xml']:
            with self.subTest(name=name):
                self.assertTrue(self.call('file',token,name,b'x')['body'].startswith('failure'))
        self.assertEqual(self.call('file',token,'x.xml',b'x',CONTENT_LENGTH=str(CHUNK_LIMIT+1))['status'],'413 Content Too Large')
        self.assertTrue(self.call('file',token,'x.xml',b'x',CONTENT_LENGTH='2')['body'].startswith('failure'))
        self.assertTrue(self.call('file',token,'x.xml',b'x',HTTP_CONTENT_ENCODING='gzip')['body'].startswith('failure'))
        self.assertEqual(self.call('file',token,'x.xml',b'x',CONTENT_LENGTH='bad')['status'],'411 Length Required')

    def test_invalid_xml_never_success(self):
        token=self.initialized()
        self.call('file',token,'bad.xml',b'<broken>')
        self.assertTrue(self.call('import',token,'bad.xml')['body'].startswith('failure'))
        self.assertFalse((self.app.store.root/'reports').exists())
        self.assertEqual(self.app.store.status()['files'][0]['status'],'received')

    def test_unsupported_orders_and_modes(self):
        token=self.initialized()
        self.assertTrue(self.call('query',token,QUERY_STRING='type=sale&mode=query')['body'].startswith('failure'))
        self.assertTrue(self.call('deactivate',token)['body'].startswith('failure'))
        self.assertEqual(self.call('file',token,'x.xml')['status'],'405 Method Not Allowed')
        self.assertTrue(self.call('init',token,QUERY_STRING='type=catalog&mode=init&mode=file')['body'].startswith('failure'))

    def test_parser_preserves_stock_prices_identifiers(self):
        report=parse_xml((FIXTURE/'demo/offers.xml').read_bytes())
        pack=report['offerPackages'][0];self.assertFalse(pack['changesOnly'])
        self.assertEqual(pack['catalogId'],'test-catalog')
        records=pack['records'];self.assertEqual(len(records),3)
        self.assertEqual(records[-1]['quantity'],'0');self.assertEqual(records[-1]['stocks'][0]['quantity'],'0')
        self.assertEqual(records[0]['prices'][1]['amount'],'46872.00')
        self.assertEqual(records[0]['prices'][1]['typeId'],'test-final')
        self.assertEqual(records[0]['properties']['Размер'],['16'])
        delta=parse_xml((FIXTURE/'changes.xml').read_bytes())['offerPackages'][0]
        self.assertTrue(delta['changesOnly']);self.assertNotIn('prices',delta['records'][0])

    def test_duplicate_ids_invalid_numbers_and_wrong_schema(self):
        original=(FIXTURE/'demo/offers.xml').read_bytes()
        for data in [original.replace(b'test-ring-17',b'test-ring-16'),
                     original.replace(b'46872.00',b'NaN'),original.replace(b'2.10',b'3.0'),
                     b'<root/>']:
            with self.assertRaises(InvalidExchange):parse_xml(data)

    def test_entities_dtd_utf16_and_deep_xml_rejected(self):
        xml='<!DOCTYPE x [<!ENTITY data SYSTEM "file:///etc/passwd">]><КоммерческаяИнформация ВерсияСхемы="2.10">&data;</КоммерческаяИнформация>'
        for encoding in ('utf-8','utf-16'):
            with self.assertRaises(InvalidExchange):parse_xml(xml.encode(encoding))
        deep='<КоммерческаяИнформация ВерсияСхемы="2.10">'+'<x>'*90+'</x>'*90+'</КоммерческаяИнформация>'
        with self.assertRaises(InvalidExchange):parse_xml(deep.encode())

    def test_windows_1251_and_utf8_bom(self):
        source=(FIXTURE/'demo/import.xml').read_text()
        cp1251=source.replace('UTF-8','windows-1251').encode('cp1251')
        self.assertEqual(parse_xml(cp1251)['counts']['products'],3)
        self.assertEqual(parse_xml(b'\xef\xbb\xbf'+source.encode())['counts']['products'],3)

    def test_node_budget_is_still_enforced(self):
        with patch('integration.exchange.parser.MAX_NODES',10):
            with self.assertRaises(InvalidExchange):
                parse_xml((FIXTURE/'demo/import.xml').read_bytes())

    def test_zip_inspection_and_safe_members(self):
        report=inspect_package(FIXTURE/'demo.zip')
        self.assertEqual(len(report['documents']),2);self.assertEqual(len(report['images']),1)
        for name in ['../escape.xml','/absolute.xml','payload.php']:
            archive=Path(self.temp.name)/'bad.zip'
            with zipfile.ZipFile(archive,'w') as z:z.writestr(name,'data')
            with self.assertRaises(InvalidExchange):list(package_files(archive))

    def test_empty_photo_is_not_silently_skipped(self):
        folder=Path(self.temp.name)/'empty-photo-package';folder.mkdir()
        (folder/'import.xml').write_bytes((FIXTURE/'demo/import.xml').read_bytes())
        (folder/'photo.jpg').write_bytes(b'')
        with self.assertRaisesRegex(InvalidExchange,'пуст'):
            inspect_package(folder)
        archive=Path(self.temp.name)/'empty-photo.zip'
        with zipfile.ZipFile(archive,'w') as z:
            z.write(folder/'import.xml','import.xml');z.writestr('photo.jpg',b'')
        with self.assertRaisesRegex(InvalidExchange,'пуст'):
            inspect_package(archive)

    def test_storage_quota(self):
        token=self.initialized()
        with patch('integration.exchange.server.TOTAL_LIMIT',2):
            self.assertTrue(self.call('file',token,'x.xml',b'123')['body'].startswith('failure'))
        self.assertEqual(len(self.app.store.status()['files']),1)  # session with no file
        self.assertIsNone(self.app.store.status()['files'][0]['name'])

    def test_private_directory_guard_and_cleanup(self):
        with self.assertRaises(InvalidExchange):Store(PUBLIC/'bad-exchange')
        token=self.initialized();self.upload(token)
        self.assertEqual(self.app.store.cleanup(now=time.time()+RETENTION+10),1)
        self.assertIsNone(self.app.store.session(token))
        self.assertEqual(self.app.store.status()['files'],[])

    def test_real_http_zip_sender_and_unchanged_storefront(self):
        files=[PUBLIC/p for p in ['offers.js','data.js','product-details.js','pricing-rules.js']]
        before=[hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
        with make_server('127.0.0.1',0,self.app,handler_class=QuietHandler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                result=send_package(FIXTURE/'demo.zip',f'http://127.0.0.1:{server.server_port}/1c-exchange','test-user',PASSWORD)
                self.assertEqual(len(result['accepted']),2)
                self.assertEqual(sum(r['offers'] for r in result['accepted']),3)
            finally:
                server.shutdown();thread.join(timeout=5)
        self.assertEqual(before,[hashlib.sha256(p.read_bytes()).hexdigest() for p in files])
        self.assertEqual(len(list((self.app.store.root/'reports').rglob('*.json'))),2)

    def test_waitress_accepts_exact_advertised_chunk_size(self):
        from waitress import create_server
        # Larger than file_limit: the first POST is exactly 2 MiB, followed by
        # a second chunk. Small fixture requests did not exercise this boundary.
        data=(FIXTURE/'demo/import.xml').read_bytes().replace(
            '</Описание>'.encode(),b'x'*CHUNK_LIMIT+'</Описание>'.encode(),1)
        source=Path(self.temp.name)/'large.xml';source.write_bytes(data)
        server=create_server(self.app,host='127.0.0.1',port=0,
                             max_request_body_size=SERVER_BODY_LIMIT,map={})
        stop=threading.Event()
        def run():
            while not stop.is_set():
                server.asyncore.loop(timeout=0.05,count=1,map=server._map)
        thread=threading.Thread(target=run,daemon=True);thread.start()
        try:
            result=send_package(source,f'http://127.0.0.1:{server.effective_port}/1c-exchange','test-user',PASSWORD)
            self.assertEqual(result['accepted'][0]['products'],3)
            received=self.app.store.status()['files'][0]
            self.assertEqual(received['size'],len(data))
            self.assertEqual(received['status'],'validated')
        finally:
            stop.set();thread.join(timeout=5)
            server.task_dispatcher.shutdown();server.close()
            self.assertFalse(thread.is_alive())


if __name__=='__main__':
    unittest.main()
