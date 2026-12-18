import html
from email.message import EmailMessage
from email.utils import formatdate
import smtplib
import ssl
from pathlib import Path

def esc(value):return html.escape(str(value), quote=True)
def money(value):return f'{value:,.2f}'.replace(',', ' ').removesuffix('.00')+' ₽'

def frame(title, body):
    return f'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0;background:#f4f4f4;color:#171717;font-family:Arial,sans-serif"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px 12px"><table role="presentation" width="600" style="width:100%;max-width:600px;background:white" cellpadding="0" cellspacing="0"><tr><td style="padding:30px 28px;border-bottom:1px solid #ddd;font-size:16px;letter-spacing:2px">ЮВЕЛИРНЫЙ МИР</td></tr><tr><td style="padding:28px"><h1 style="font-family:Georgia,serif;font-size:30px;line-height:1.2;font-weight:normal;margin:0 0 24px">{esc(title)}</h1>{body}</td></tr><tr><td style="padding:24px 28px;border-top:1px solid #ddd;font-size:12px;color:#666;line-height:1.6">Ювелирный мир · Тюмень<br>Цена и наличие могут измениться. Перед покупкой подтвердите их в салоне.</td></tr></table></td></tr></table></body></html>'''

def button(label, url):return f'<p style="margin:24px 0"><a href="{esc(url)}" style="display:inline-block;background:#171717;color:white;padding:15px 24px;text-decoration:none;font-size:14px">{esc(label)}</a></p>'
def product_rows(items):
    return ''.join(f'''<tr><td width="112" valign="top" style="padding:18px 12px 18px 0;border-top:1px solid #ddd"><a href="{esc(p['url'])}"><img src="{esc(p['image'])}" width="100" height="100" alt="{esc(p['name'])}" style="display:block;object-fit:contain;background:white;border:0"></a></td><td valign="top" style="padding:18px 0;border-top:1px solid #ddd"><a href="{esc(p['url'])}" style="font-size:16px;color:#171717;text-decoration:none;line-height:1.5">{esc(p['name'])}</a><p style="font-size:13px;color:#666">{esc(p.get('sizeLabel',''))}</p><p style="font-size:18px;font-weight:bold">{('от ' if p.get('fromPrice') else '')+money(p['price'])}</p><a href="{esc(p['url'])}" style="font-size:13px;color:#171717">Посмотреть украшение →</a></td></tr>''' for p in items)

def render(kind, payload):
    if kind in ['login','reset','email']:
        title='Подтверждение электронной почты' if kind=='email' else 'Восстановление пароля'
        text=f"{title} в Ювелирном мире. Код: {payload['code']}. Действует 10 минут. Никому не сообщайте этот код. Если вы не запрашивали вход, проигнорируйте письмо."
        body=f'<p>{esc(title)}: введите код на сайте, чтобы продолжить.</p><p style="font-size:36px;letter-spacing:8px;font-weight:bold">{esc(payload["code"])}</p><p>Код действует 10 минут. Никому его не сообщайте.</p><p style="font-size:13px;color:#666">Если вы не запрашивали вход, просто проигнорируйте письмо.</p>'
    elif kind=='wishlist':
        title=payload['title'];items=payload['items']
        text=title+'\n\n'+payload.get('note','')+'\n\n'+'\n\n'.join(p['name']+'\n'+money(p['price'])+'\n'+p['url'] for p in items)
        body='<p style="line-height:1.7">Для особенного повода — и просто так. Подборка украшений, которые хочется сохранить.</p>'
        if payload.get('note'):body+=f'<p style="line-height:1.7">{esc(payload["note"])}</p>'
        body+='<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'+product_rows(items)+'</table>'
        if payload.get('shareUrl'):body+=button('Открыть весь виш-лист',payload['shareUrl']);text+='\n'+payload['shareUrl']
    elif kind in ['order','order-manager']:
        manager=kind=='order-manager'
        title=('Новый заказ ' if manager else 'Заказ принят: ')+payload['number']
        items=payload['items']
        lines=[f"{i['name']} — {i['sizeLabel']} — {money(i['price']*i['qty'])}" for i in items]
        text=title+'\n\n'+'\n'.join(lines)+f"\n\nИтого: {money(payload['amount'])}\nПолучение: {payload['delivery']}{(': '+payload['place']) if payload.get('place') else ''}\nОплата: {payload['payment']}"
        body=f'<p style="line-height:1.7">{"Заказ с сайта. Свяжитесь с покупателем и подтвердите наличие." if manager else esc(payload.get("intro") or "Спасибо! Менеджер свяжется с вами, подтвердит наличие и время получения.")}</p>'
        if manager:
            text+=f"\n\nПокупатель: {payload['name']}\nТелефон: {payload['phone']}\nПочта: {payload.get('email') or '—'}\nКомментарий: {payload.get('comment') or '—'}"
            body+=f'<p style="line-height:1.7"><b>{esc(payload["name"])}</b><br>{esc(payload["phone"])}<br>{esc(payload.get("email") or "")}</p>'
            if payload.get('comment'):body+=f'<p style="line-height:1.7;color:#555">{esc(payload["comment"])}</p>'
        body+='<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'+product_rows([dict(i,price=i['price']*i['qty']) for i in items])+'</table>'
        body+=f'<p style="font-size:18px"><b>Итого: {money(payload["amount"])}</b></p><p style="line-height:1.7">Получение: {esc(payload["delivery"])}{(": "+esc(payload["place"])) if payload.get("place") else ""}<br>Оплата: {esc(payload["payment"])}</p>'
        if payload.get('payable') and not manager:body+='<p style="font-size:13px;color:#666">Ссылку на онлайн-оплату пришлём после подтверждения заказа.</p>'
    elif kind=='lead-manager':
        title='Заявка '+payload['number']+': '+payload['kind']
        text=f"{title}\n\n{payload['name']}\nТелефон: {payload.get('phone') or '—'}\nПочта: {payload.get('email') or '—'}\n\n{payload.get('message') or ''}"
        body=f'<p style="line-height:1.7"><b>{esc(payload["name"])}</b><br>{esc(payload.get("phone") or "")}<br>{esc(payload.get("email") or "")}</p>'
        if payload.get('message'):body+=f'<p style="line-height:1.7;color:#555;white-space:pre-line">{esc(payload["message"])}</p>'
        if payload.get('product'):
            item=payload['product'];text+=f"\n\nУкрашение: {item['name']} — {item['url']}"
            body+='<table role="presentation" width="100%">'+product_rows([dict(item,sizeLabel=('Размер '+str(item.get('size'))) if item.get('size') else '')])+'</table>'
    elif kind=='order-status':
        title='Заказ '+payload['number']+': '+payload['statusText']
        text=f"{title}\n\n{payload.get('message') or ''}\n\nСумма: {money(payload['amount'])}\nПолучение: {payload['delivery']}{(': '+payload['place']) if payload.get('place') else ''}"
        body=f'<p style="line-height:1.7">Статус вашего заказа изменился: <b>{esc(payload["statusText"])}</b>.</p>'
        if payload.get('message'):body+=f'<p style="line-height:1.7">{esc(payload["message"])}</p>'
        body+='<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'+product_rows([dict(i,price=i['price']*i['qty']) for i in payload['items']])+'</table>'
        body+=f'<p style="font-size:18px"><b>Итого: {money(payload["amount"])}</b></p><p style="font-size:13px;color:#666">Вопросы по заказу: +7 963 061 11 11.</p>'
    else:
        title='Цена украшения изменилась';p=payload['item']
        direction='снизилась' if payload['new']<payload['old'] else 'повысилась'
        text=f"Цена {direction}: {money(payload['old'])} → {money(payload['new'])}.\n{p['name']}\n{p.get('sizeLabel','')}\n{p['url']}\nОтключить уведомления: {payload['unsubscribe']}"
        body=f'<p>Вы следите за этим украшением. Его цена {direction}.</p><p style="font-size:22px"><span style="color:#777;text-decoration:line-through">{money(payload["old"])}</span> → <b>{money(payload["new"])}</b></p>'
        body+='<table role="presentation" width="100%">'+product_rows([p])+'</table>'+button('Посмотреть украшение',p['url'])+f'<p style="font-size:12px;color:#666">{esc(payload.get("priceBasis",""))}</p><p><a href="{esc(payload["unsubscribe"])}" style="color:#666;font-size:12px">Отключить уведомления об этом украшении</a></p>'
    return title,text,frame(title,body)

def deliver(config, job, directory):
    subject,text,markup=render(job['kind'],job['payload'])
    message=EmailMessage();message['Subject']=subject;message['From']=config['from'];message['To']=job['recipient']
    message['Date']=formatdate(localtime=False);message['Message-ID']=f"<um-{job.get('message_id',job['id'])}@{config['from'].split('@')[-1]}>"
    message.set_content(text);message.add_alternative(markup,subtype='html')
    if config['mode']=='file':
        destination=Path(directory)/'outbox';destination.mkdir(exist_ok=True,mode=0o700)
        path=destination/(str(job['id'])+'.eml');path.write_bytes(message.as_bytes());path.chmod(0o600)
        return 'preview'
    context=ssl.create_default_context()
    connection=smtplib.SMTP_SSL(config['host'],config['port'],timeout=20,context=context) if config.get('tls')=='ssl' else smtplib.SMTP(config['host'],config['port'],timeout=20)
    with connection as smtp:
        if config.get('tls')!='ssl':smtp.starttls(context=context)
        if config.get('username'):smtp.login(config['username'],config['password'])
        smtp.send_message(message)
    return 'sent'
