"""Create a visual review sheet and explicitly approve exact cutout files after inspection."""
import argparse,base64,hashlib,html,io,json,mimetypes
from pathlib import Path
from PIL import Image
from process_photos import atomic_write

ROOT=Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--input',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--files',nargs='+',required=True)
p.add_argument('--report',type=Path,default=ROOT/'preview/photo-mask-review.html')
p.add_argument('--policy',type=Path,default=ROOT/'photo-worker/photo-policy.json')
p.add_argument('--approve',action='store_true',help='Use only after inspecting the generated comparison')
a=p.parse_args()
m=json.loads((a.output/'manifest.json').read_text());policy=json.loads(a.policy.read_text());blocks=[]
def data_url(path):
 mime=mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
 return 'data:'+mime+';base64,'+base64.b64encode(path.read_bytes()).decode()
for name in a.files:
 if Path(name).name!=name:raise ValueError('Exact source filename required')
 record=m['photos'][name];original=a.input/name;cutout=a.output/record['file']
 with Image.open(cutout) as im:
  buf=io.BytesIO();im.getchannel('A').save(buf,format='PNG')
 mask='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
 blocks.append('<h2>'+html.escape(name)+'</h2><div class="grid">'+''.join('<figure class="'+cls+'"><img src="'+src+'"><figcaption>'+title+'</figcaption></figure>' for cls,src,title in [('white',data_url(original),'Оригинал'),('paper',data_url(cutout),'Маска на фоне сайта'),('dark',data_url(cutout),'Проверка на тёмном фоне'),('mask',mask,'Белое — непрозрачное изделие')])+'</div>')
 if a.approve:
  policy.setdefault('approved_cutouts',{})[name]={'signature':record['signature'],'output_sha256':hashlib.sha256(cutout.read_bytes()).hexdigest()}
report='<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Проверка масок</title><style>body{font:16px system-ui;margin:24px;background:#f2eee8}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}figure{margin:0;padding:12px}img{width:100%;height:auto}.white{background:white}.dark,.mask{background:#222;color:white}figcaption{padding-top:12px}@media(max-width:800px){.grid{grid-template-columns:1fr 1fr}}</style><h1>Проверка удаления фона</h1><p>Сравните контур, блики, камни и отверстия. Не подтверждайте маску, если часть изделия прозрачна. RGB изделия не ретушируется.</p>'+''.join(blocks)+'</html>'
atomic_write(a.report,report.encode())
if a.approve:atomic_write(a.policy,(json.dumps(policy,ensure_ascii=False,indent=2)+'\n').encode())
print(json.dumps({'report':str(a.report),'approved':a.files if a.approve else []}))
