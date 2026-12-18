"""Local review of an immutable catalogue snapshot. The storefront and 1C are read-only."""
import argparse
import csv
import hashlib
import io
import json
import mimetypes
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
DATA = (ROOT / 'snapshot.json').read_bytes()
SNAPSHOT = hashlib.sha256(DATA).hexdigest()
catalog = json.loads(DATA)
cases = {c['id']: c for c in catalog['cases']}
items = catalog['items']
models = catalog['models']
photos = {i['img'] for i in items.values() if i['img']}
actions = {'edit':'Исправить поле', 'join':'Одна модель на сайте', 'distinct':'Разные модели',
           'split':'Выделить в отдельную карточку', 'keep':'Оставить как есть', 'check':'Нужна проверка'}
FIELDS = set().union(*(i['fields'] for i in items.values()))
dbfile = None

def connection():
    db = sqlite3.connect(dbfile, timeout=10)
    db.row_factory = sqlite3.Row
    return db

def allowed(c):
    return set(j for i in c['ids'] for j in models[items[i]['model']]['ids']) if c['kind'] in ('weak','pair') else set(c['ids'])

def validate(c, rules):
    if not isinstance(rules,list) or len(rules)>150: raise ValueError('Некорректный список решений')
    candidates = allowed(c)
    normalized = []
    seen = {}
    for r in rules:
        action = r['action']; ids = r['ids']; field = r.get('field',''); value = r.get('value',''); note = r.get('note','')
        if action not in actions or not isinstance(ids,list) or not ids or not set(ids)<=candidates: raise ValueError('Проверьте действие и позиции')
        if not all(isinstance(v,str) and len(v)<=3000 for v in (field,value,note)): raise ValueError('Слишком длинное значение')
        if action=='edit' and (field not in FIELDS or not value.strip()): raise ValueError('Укажите поле и новое значение')
        if action in ('join','distinct') and (c['kind'] not in ('pair','weak') or set(ids)!=candidates):raise ValueError('Для сравнения моделей нужны обе карточки целиком')
        if action=='split' and (c['kind']!='mixed' or set(ids)==candidates): raise ValueError('Выберите экземпляры для отдельной карточки')
        if action in ('keep','check') and set(ids)!=candidates: raise ValueError('Укажите решение для всего случая')
        if len(rules)>1 and action in ('keep','check'): raise ValueError('Это самостоятельное решение по случаю')
        for i in ids:
            key=(i,field if action=='edit' else 'group')
            if key in seen:raise ValueError('По одному экземпляру уже задано решение для этого поля или группы')
            seen[key]=True
        normalized.append(dict(action=action,ids=sorted(set(ids)),field=field if action=='edit' else '',value=value.strip() if action=='edit' else '',note=note.strip()))
    return normalized

def records(db):
    return {r['cid']:dict(version=r['version'],rules=json.loads(r['rules']),updated=r['updated'])
            for r in db.execute('SELECT cid,version,rules,updated FROM decisions WHERE snapshot=?',(SNAPSHOT,))}

def export(states):
    rows=[]; values=defaultdict(set); parents={}; distinct=[]
    def root(x):
        parents.setdefault(x,x)
        while parents[x]!=x:
            parents[x]=parents[parents[x]];x=parents[x]
        return x
    for cid,record in states.items():
        c=cases[cid]
        for n,r in enumerate(record['rules'],1):
            a=r['action']; field=r['field']; scope=sorted({items[i]['model'] for i in r['ids']})
            if a=='join':
                for m in scope[1:]:parents[root(m)]=root(scope[0])
            if a=='distinct':distinct.append((cid,scope))
            for i in r['ids']:
                it=items[i];old=it['fields'].get(field,'') if a=='edit' else it['model']
                if a=='edit':values[i,field].add(r['value'])
                rows.append(dict(case=cid,choice=n,category=c['cls'],action=actions[a],sku=i,article=it['article'],name=it['fields']['Наименование'],size=it['size'],weight=it['weight'],field=field,old=old,new=r['value'],models=' | '.join(scope),note=r['note'],conflict=''))
    bad={cid for cid,scope in distinct if len({root(m) for m in scope})<len(scope)}
    bad_roots={root(items[cases[cid]['ids'][0]]['model']) for cid in bad}
    splits=defaultdict(set)
    for record in states.values():
        for r in record['rules']:
            if r['action']=='split':
                for i in r['ids']:splits[i].add(tuple(r['ids']))
    for row in rows:
        if len(values[row['sku'],row['field']])>1:row['conflict']='Выбраны разные значения для одного поля'
        if row['case'] in bad or (row['action']==actions['join'] and root(items[row['sku']]['model']) in bad_roots):row['conflict']='Для моделей выбраны объединение и разделение'
        if row['action']==actions['split'] and len(splits[row['sku']])>1:row['conflict']='Экземпляр включён в разные новые карточки'
    saved={k:v for k,v in states.items() if v['rules']}
    consolidated = {}
    for row in rows:
        action = row['action']
        # A split is defined by the chosen subset, even if two cases mention the same model.
        scope = (row['case'], row['choice']) if action == actions['split'] else row['models']
        key = (row['sku'], action, row['field'], row['new'], scope if action != actions['edit'] else '')
        if key not in consolidated:
            consolidated[key] = dict(row, sources=[], categories=[], notes=[], conflicts=[])
        entry = consolidated[key]
        for dest, val in [('sources', f"{row['case']} / {row['choice']}"), ('categories', row['category']),
                          ('notes', row['note']), ('conflicts', row['conflict'])]:
            if val and val not in entry[dest]:
                entry[dest].append(val)
    changes = []
    for entry in sorted(consolidated.values(), key=lambda e: (e['article'], e['sku'], e['action'], e['field'])):
        entry['status'] = ('Согласовать конфликт' if entry['conflicts'] else
                           'Уточнить у специалиста' if entry['action'] == actions['check'] else
                           'Без изменений' if entry['action'] == actions['keep'] or
                           (entry['action'] == actions['edit'] and entry['old'] == entry['new']) else
                           'Правка поля' if entry['action'] == actions['edit'] else 'Решение по группировке')
        changes.append(entry)
    needs_check = sum(any(r['action'] == 'check' for r in v['rules']) for v in saved.values())
    return dict(format=2,snapshot=SNAPSHOT,sourceDate=catalog['date'],exported=datetime.now(timezone.utc).isoformat(),
                total=len(cases),reviewed=len(saved),pending=len(cases)-len(saved),needsCheck=needs_check,resolved=len(saved)-needs_check,
                decisions={k:dict(**v,case=cases[k]) for k,v in saved.items()},positions=rows,consolidated=changes)

class Handler(BaseHTTPRequestHandler):
    def send(self,status,body,ctype='application/json; charset=utf-8',name=None):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False,separators=(',',':')).encode()
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store' if not self.path.startswith('/assets/') else 'private, max-age=86400')
        self.send_header('X-Content-Type-Options','nosniff')
        if name:self.send_header('Content-Disposition','attachment; filename="'+name+'"')
        self.end_headers();self.wfile.write(body)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/api/snapshot':return self.send(200,DATA)
        if path in ('/api/decisions','/export.json','/export.csv'):
            with connection() as db:states=records(db)
            if path=='/api/decisions':return self.send(200,dict(snapshot=SNAPSHOT,records=states))
            payload=export(states)
            if path.endswith('json'):return self.send(200,payload,name='catalog-decisions.json')
            fp=io.StringIO();writer=csv.writer(fp,delimiter=';')
            columns = [('status','Статус'), ('sku','ID экземпляра 1С'), ('article','Артикул'), ('name','Исходное наименование 1С'),
                       ('size','Размер'), ('weight','Вес, г'), ('action','Действие'), ('field','Поле'), ('old','Было / ID карточки'),
                       ('new','Выбрано'), ('models','Связанные карточки сайта'), ('sources','Случай / номер решения'),
                       ('categories','Классы'), ('notes','Комментарии'), ('conflicts','Конфликты')]
            writer.writerow([label for _, label in columns])
            for row in payload['consolidated']:
                cells = [' | '.join(row[k]) if isinstance(row[k],list) else row[k] for k,_ in columns]
                writer.writerow([("'" + v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v) for v in cells])
            return self.send(200,fp.getvalue().encode('utf-8-sig'),'text/csv; charset=utf-8','catalog-decisions.csv')
        if path in ('/','/index.html','/style.css','/app.js'):
            file=ROOT/'static'/('index.html' if path=='/' else path[1:])
        elif path.lstrip('/') in photos or path=='/assets/catalog-no-photo.png':
            file=PROJECT/'preview'/path.lstrip('/')
        else:return self.send(404,{'error':'Не найдено'})
        if not file.is_file():return self.send(404,{'error':'Файл отсутствует'})
        self.send(200,file.read_bytes(),mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
    def do_POST(self):
        cid=self.path.removeprefix('/api/decisions/')
        if not self.path.startswith('/api/decisions/') or cid not in cases:return self.send(404,{})
        if self.headers.get('Origin') not in (None,'http://'+self.headers.get('Host','')) or self.headers.get_content_type()!='application/json':return self.send(403,{})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<500000:raise ValueError('Некорректный размер запроса')
            body=json.loads(self.rfile.read(length));rules=validate(cases[cid],body['rules'])
            with connection() as db:
                db.execute('BEGIN IMMEDIATE')
                row=db.execute('SELECT version FROM decisions WHERE snapshot=? AND cid=?',(SNAPSHOT,cid)).fetchone()
                version=row[0] if row else 0
                if body['snapshot']!=SNAPSHOT or body['version']!=version:return self.send(409,{'error':'Решение изменено в другой вкладке. Обновите страницу, чтобы увидеть актуальную запись.'})
                updated=datetime.now(timezone.utc).isoformat()
                db.execute('INSERT OR REPLACE INTO decisions VALUES(?,?,?,?,?)',(SNAPSHOT,cid,version+1,json.dumps(rules,ensure_ascii=False),updated))
            self.send(200,dict(version=version+1,updated=updated,rules=rules))
        except (ValueError,KeyError,TypeError) as error:self.send(400,{'error':str(error)})

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8771)
    parser.add_argument('--db',type=Path,default=PROJECT/'.local/catalog-decisions/choices.sqlite3')
    args=parser.parse_args();dbfile=args.db;dbfile.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with connection() as db:db.execute('CREATE TABLE IF NOT EXISTS decisions(snapshot TEXT,cid TEXT,version INTEGER,rules TEXT,updated TEXT,PRIMARY KEY(snapshot,cid))')
    ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
