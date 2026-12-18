import argparse
import json
import logging
import os
from pathlib import Path
import secrets
import sys
import zipfile
from .server import App, SERVER_BODY_LIMIT, Store, private_path
from .client import inspect_package, send_package
from .parser import InvalidExchange


def credentials(path):
    path=private_path(path)
    if os.name=='posix' and path.stat().st_mode & 0o077:
        raise InvalidExchange('Файл доступов должен иметь права 600: chmod 600 '+str(path))
    value=json.loads(path.read_text())
    if not isinstance(value.get('username'),str) or not isinstance(value.get('password'),str):
        raise InvalidExchange('В файле нужны username и password')
    return value


def main():
    parser=argparse.ArgumentParser(description='Приёмник CommerceML: приём и проверка, без публикации на витрине')
    commands=parser.add_subparsers(dest='command',required=True)
    init=commands.add_parser('init',help='Создать отдельные локальные доступы (пароль не выводится)')
    init.add_argument('--credentials',default='.local/1c-credentials.json')
    init.add_argument('--username',default=os.getenv('UM_1C_USERNAME','exchange-1c'),help='логин обмена 1С (или переменная UM_1C_USERNAME)')
    serve=commands.add_parser('serve',help='Запустить приёмник')
    serve.add_argument('--auto-publish',action='store_true',help='Queue full snapshots for the automatic publication worker')
    serve.add_argument('--credentials',default='.local/1c-credentials.json')
    serve.add_argument('--data-dir',default='.local/1c-exchange')
    serve.add_argument('--host',default='127.0.0.1')
    serve.add_argument('--port',type=int,default=8768)
    inspect=commands.add_parser('inspect',help='Проверить XML/ZIP/папку офлайн')
    inspect.add_argument('source')
    inspect.add_argument('--output',default='.local/1c-inspection.json')
    send=commands.add_parser('send',help='Отправить XML/ZIP/папку по протоколу 1С')
    send.add_argument('source')
    send.add_argument('--url',default='http://127.0.0.1:8768/1c-exchange')
    send.add_argument('--credentials',default='.local/1c-credentials.json')
    for command in ('status','cleanup'):
        sub=commands.add_parser(command)
        sub.add_argument('--data-dir',default='.local/1c-exchange')
    args=parser.parse_args()
    try:
        if args.command=='init':
            path=private_path(args.credentials)
            path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            # Never overwrite an existing exchange password.
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w') as output:
                json.dump({'username':args.username,'password':secrets.token_urlsafe(36)},output,indent=2)
            print('Создан закрытый файл доступов: '+str(path))
        elif args.command=='serve':
            from waitress import serve
            secret=credentials(args.credentials)
            app=App(args.data_dir,secret['username'],secret['password'],auto_publish=args.auto_publish)
            logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
            print(f'Приёмник: http://{args.host}:{args.port}/1c-exchange; автопубликация: {args.auto_publish}',flush=True)
            serve(app,host=args.host,port=args.port,threads=4,max_request_body_size=SERVER_BODY_LIMIT,
                  max_request_header_size=16384,channel_timeout=60,connection_limit=64,
                  trusted_proxy='127.0.0.1',trusted_proxy_headers={'x-forwarded-proto'},trusted_proxy_count=1)
        elif args.command=='inspect':
            result=inspect_package(args.source,args.output)
            print(json.dumps({'documents':[{'filename':d['filename'],**d['counts']} for d in result['documents']],
                              'images':len(result['images']),'report':str(Path(args.output).resolve()),'published':False},ensure_ascii=False,indent=2))
        elif args.command=='send':
            secret=credentials(args.credentials)
            print(json.dumps(send_package(args.source,args.url,secret['username'],secret['password']),ensure_ascii=False,indent=2))
        elif args.command=='status':
            print(json.dumps(Store(args.data_dir).status(),ensure_ascii=False,indent=2))
        elif args.command=='cleanup':
            print('Удалено сеансов старше 14 дней: '+str(Store(args.data_dir).cleanup()))
    except (InvalidExchange,OSError,ValueError,zipfile.BadZipFile) as exc:
        print('Ошибка: '+str(exc),file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
