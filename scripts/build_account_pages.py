"""Add persistent account entry points and regenerate the two account shells."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parent.parent
P=ROOT/'preview'
ICON='<a class="iconbtn account-link" href="account.html" aria-label="Личный кабинет"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="12" cy="8" r="3.5"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/></svg></a>'

def apply():
    for path in P.glob('*.html'):
        text=path.read_text()
        if 'class="head__tools"' not in text:continue
        if 'src="local-preview.js' not in text:text=text.replace('<head>','<head>\n<script src="local-preview.js?v=20261116-http"></script>',1)
        if 'class="iconbtn account-link"' not in text:text=text.replace('<button class="iconbtn" type="button" data-open="favorites"',ICON+'<button class="iconbtn" type="button" data-open="favorites"')
        if 'href="account.css' not in text:text=text.replace('</head>','<link rel="stylesheet" href="account.css?v=20261116-password">\n</head>')
        if 'src="account-client.js' not in text:text=re.sub(r'(<script src="common.js[^>]+>)',r'<script src="account-client.js?v=20261116-password"></script>\n\1',text)
        if 'src="account-page.js' not in text:text=text.replace('</body>','<script src="account-page.js?v=20261116-password"></script>\n</body>')
        text=re.sub(r'(common|product-page)\.js\?v=[^"\s]+',r'\1.js?v=20261116-categories',text)
        text=re.sub(r'(account(?:-client|-page)?\.(?:js|css))\?v=[^\"\s]+',r'\1?v=20261116-password',text)
        path.write_text(text)
    index=(P/'index.html').read_text();prefix=index[:index.index('<main id="main">')];suffix=index[index.index('<footer class="foot">'):]
    for key,title,container in [('account','Личный кабинет','account-root'),('wishlist','Виш-лист','wishlist-root')]:
        head=re.sub(r'<title>.*?</title>','<title>'+title+' — Ювелирный мир</title>',prefix)
        head=re.sub(r'<meta name="description" content="[^"]*">','<meta name="description" content="Избранные украшения и личные виш-листы Ювелирного мира."><meta name="robots" content="noindex, nofollow">',head)
        main='<main id="main" class="shell account-page"><nav class="crumbs" aria-label="Хлебные крошки"><a href="index.html">Главная</a><span aria-hidden="true"> / </span><span>'+title+'</span></nav><div id="'+container+'"><p role="status">Загружаем ваш выбор…</p></div><noscript>Для работы кабинета включите JavaScript.</noscript></main>\n'
        (P/(key+'.html')).write_text(head+main+suffix)
if __name__=='__main__':apply()
