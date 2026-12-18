"""Offline inspection and a test sender using the same protocol as 1C."""
import base64
import json
from pathlib import Path
import stat
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from .parser import InvalidExchange, safe_name, parse_xml, MAX_XML
from .server import SESSION_LIMIT, FILE_LIMIT, atomic_json, private_path


def package_files(source):
    """Yield safe names and bytes. ZIP is inspected, never extracted to disk."""
    source = Path(source)
    if source.is_file() and source.suffix.lower() == '.zip':
        with zipfile.ZipFile(source) as archive:
            entries = [e for e in archive.infolist() if not e.is_dir()]
            if not entries or len(entries)>5000 or sum(e.file_size for e in entries)>SESSION_LIMIT:
                raise InvalidExchange('ZIP пуст или превышает лимит размера / количества файлов')
            names = set()
            for entry in entries:
                safe_name(entry.filename)
                if entry.filename in names or stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1:
                    raise InvalidExchange('ZIP содержит повторные имена, ссылки или зашифрованные файлы')
                names.add(entry.filename)
                limit = MAX_XML if entry.filename.lower().endswith('.xml') else FILE_LIMIT
                if not 0 < entry.file_size <= limit:
                    raise InvalidExchange('Файл внутри ZIP пуст или превышает лимит: ' + entry.filename)
            for entry in entries:
                with archive.open(entry) as stream:
                    data = stream.read(FILE_LIMIT+1)
                if len(data) != entry.file_size or len(data)>FILE_LIMIT:
                    raise InvalidExchange('Неверный размер содержимого ZIP')
                yield entry.filename, data
    elif source.is_dir():
        files = sorted(source.rglob('*'))
        if any(p.is_symlink() for p in files):
            raise InvalidExchange('Папка не должна содержать символические ссылки')
        files = [p for p in files if p.is_file()]
        if not files or len(files)>5000 or sum(p.stat().st_size for p in files)>SESSION_LIMIT:
            raise InvalidExchange('Папка пуста или превышает лимит')
        for p in files:
            name = safe_name(p.relative_to(source).as_posix())
            limit = MAX_XML if p.suffix.lower()=='.xml' else FILE_LIMIT
            if not 0 < p.stat().st_size <= limit:
                raise InvalidExchange('Файл пуст или превышает лимит: ' + name)
            yield name,p.read_bytes()
    elif source.is_file():
        name = safe_name(source.name)
        if source.stat().st_size > MAX_XML or source.suffix.lower()!='.xml':
            raise InvalidExchange('Ожидается XML, ZIP или папка обмена')
        yield name,source.read_bytes()
    else:
        raise InvalidExchange('Файл или папка не найдены')


def inspect_package(source, output=None):
    report = {'mode':'offline-inspection','published':False,'documents':[],'images':[],
              'note':'Это проверка файлов. HTTP-обмен проверяется командой send.'}
    for name,data in package_files(source):
        if name.lower().endswith('.xml'):
            report['documents'].append({'filename':name,**parse_xml(data)})
        else:
            report['images'].append({'filename':name,'bytes':len(data)})
    if not report['documents']:
        raise InvalidExchange('В пакете нет XML')
    if output:
        atomic_json(private_path(output),report)
    return report


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise InvalidExchange('Адрес обмена перенаправляет запрос; укажите конечный HTTPS-адрес')


def send_package(source, url, username, password):
    address = urllib.parse.urlsplit(url)
    if address.username or address.password or address.query or address.fragment:
        raise InvalidExchange('Адрес должен быть без пароля, query и fragment')
    if address.scheme!='https' and not (address.scheme=='http' and address.hostname in ('127.0.0.1','localhost','::1')):
        raise InvalidExchange('Для внешнего сервера требуется HTTPS')
    # Validate ALL XML before starting any remote operation.
    inspected = inspect_package(source)
    opener = urllib.request.build_opener(NoRedirect())
    authorization = 'Basic '+base64.b64encode((username+':'+password).encode()).decode()
    cookie = ''
    def request(mode, filename=None, data=None):
        args = {'type':'catalog','mode':mode}
        if filename:
            args['filename']=filename
        headers = {'Authorization':authorization}
        if cookie:
            headers['Cookie']=cookie
        if data is not None:
            headers['Content-Type']='application/octet-stream'
        req = urllib.request.Request(url+'?'+urllib.parse.urlencode(args),headers=headers,data=data)
        try:
            with opener.open(req,timeout=60) as response:
                result = response.read(65537)
                if len(result)>65536:
                    raise InvalidExchange('Слишком длинный ответ сервера')
                result = result.decode('utf-8-sig').splitlines()
        except urllib.error.HTTPError as exc:
            raise InvalidExchange('Сервер вернул HTTP '+str(exc.code)+' при '+mode) from exc
        if not result or result[0]=='failure':
            raise InvalidExchange('Ошибка обмена '+mode+': '+' '.join(result[1:])[:500])
        return result
    auth = request('checkauth')
    if len(auth)<3 or auth[0]!='success' or not auth[1] or not auth[2]:
        raise InvalidExchange('Некорректный ответ checkauth')
    cookie = auth[1]+'='+auth[2]
    init = request('init')
    parameters = dict(line.split('=',1) for line in init if '=' in line)
    limit = int(parameters.get('file_limit','0'))
    if not 0<limit<=64*1024*1024 or parameters.get('zip') not in ('no','yes'):
        raise InvalidExchange('Некорректный ответ init')
    # No ZIP transport: zip=no is explicitly supported by the standard.
    for name,data in package_files(source):
        for offset in range(0,len(data),limit):
            if request('file',name,data[offset:offset+limit])[0]!='success':
                raise InvalidExchange('Сервер не подтвердил часть файла')
    results=[]
    for document in inspected['documents']:
        for _ in range(100):
            result=request('import',document['filename'])
            if result[0]=='success':
                results.append({'filename':document['filename'],**document['counts']});break
            if result[0]!='progress':
                raise InvalidExchange('Неизвестный ответ import')
        else:
            raise InvalidExchange('Превышено число шагов import')
    if request('complete')[0] != 'success':
        raise InvalidExchange('Сервер не подтвердил завершение обмена')
    return {'transport':'HTTP CommerceML','accepted':results,
            'note':'Для нашего приёмника success означает приём и проверку, а не публикацию на витрине.'}
