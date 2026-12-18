"""Whitelist HTML for texts edited in the admin's visual editor.

Only structural tags survive; scripts, styles, event handlers and unknown
attributes are dropped. Links may point to this site, https, mailto or tel.
"""
from html import escape
from html.parser import HTMLParser
import re

BLOCK = {'p', 'h2', 'h3', 'h4', 'ul', 'ol', 'li', 'blockquote', 'figure', 'figcaption', 'table', 'thead', 'tbody', 'tr', 'th', 'td'}
INLINE = {'strong', 'b', 'em', 'i', 'u', 's', 'a', 'span', 'sup', 'sub'}
VOID = {'br', 'img', 'hr'}
DROP = {'script', 'style', 'iframe', 'object', 'embed', 'svg', 'math', 'template', 'noscript', 'form', 'input', 'button', 'select', 'textarea'}
RENAME = {'h1': 'h2', 'h5': 'h4', 'h6': 'h4', 'div': 'p', 'section': 'p', 'article': 'p'}
SAFE_URL = re.compile(r'^(?:https?://|mailto:|tel:|/|#|[a-z0-9][a-z0-9._/-]*\.html(?:[?#][^\s"<>]*)?$|[a-z0-9][a-z0-9._/-]*(?:[?#][^\s"<>]*)?$)', re.I)
SAFE_IMAGE = re.compile(r'^(?:/media/content/[0-9a-f]{32}\.webp|/?assets/[A-Za-z0-9._/-]+\.(?:webp|jpe?g|png)|https://[^\s"<>]+)$')


def safe_url(value, image=False):
    value = (value or '').strip()
    if not value or any(c in value for c in '<>"\'`\\') or re.match(r'^\s*(?:javascript|data|vbscript):', value, re.I):
        return ''
    if image:
        return value if SAFE_IMAGE.match(value) else ''
    return value if SAFE_URL.match(value) else ''


class Cleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in DROP:
            self.skip += 1
            return
        if self.skip:
            return
        tag = RENAME.get(tag, tag)
        a = dict(attrs)
        if tag in VOID:
            if tag == 'img':
                src = safe_url(a.get('src'), image=True)
                if src:
                    self.out.append('<img src="' + escape(src) + '" alt="' + escape(a.get('alt') or '') + '" loading="lazy">')
            else:
                self.out.append('<' + tag + '>')
            return
        if tag not in BLOCK and tag not in INLINE:
            return
        if tag == 'a':
            href = safe_url(a.get('href'))
            external = href.startswith('http')
            self.out.append('<a href="' + escape(href) + '"' + (' target="_blank" rel="noopener"' if external else '') + '>' if href else '<a>')
        elif tag == 'span':
            self.out.append('<span>')
        else:
            self.out.append('<' + tag + '>')
        self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID and tag.lower() not in DROP:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in DROP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        tag = RENAME.get(tag, tag)
        if tag in self.stack:
            while self.stack:
                top = self.stack.pop()
                self.out.append('</' + top + '>')
                if top == tag:
                    break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(escape(data, quote=False))

    def result(self):
        while self.stack:
            self.out.append('</' + self.stack.pop() + '>')
        html = ''.join(self.out)
        html = re.sub(r'<(p|span|strong|b|em|i|a)>\s*</\1>', '', html)
        return html.strip()


def clean_html(value, limit=200_000):
    if not isinstance(value, str):
        return ''
    if len(value) > limit:
        raise ValueError('Текст слишком длинный.')
    cleaner = Cleaner()
    cleaner.feed(value)
    cleaner.close()
    return cleaner.result()


def text_of(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html or '')).strip()
