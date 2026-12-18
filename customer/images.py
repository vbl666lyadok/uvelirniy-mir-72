"""Уменьшенные копии фото товаров.

Из 1С приходят оригиналы до 6 МБ (3000×4000), а в карточке каталога фото занимает 200 px.
Адрес /img/<ширина>/<имя файла из assets/1c/media> отдаёт WebP нужного размера. Копия делается
при первом запросе и хранится на диске; имя исходника — хэш содержимого, поэтому копия не устаревает.
"""
import re
import threading
from pathlib import Path

WIDTHS = (400, 1200)
NAME = re.compile(r'[0-9a-f]{64}\.(?:jpe?g|png|gif|webp)', re.I)


class Thumbnails:
    def __init__(self, static, cache):
        self.source = Path(static) / 'assets' / '1c' / 'media'; self.cache = Path(cache)
        self.lock = threading.Lock(); self.busy = {}

    def path(self, width, name):
        """Файл копии или None (неизвестный размер или имя). Ошибка чтения исходника — исключение."""
        if width not in WIDTHS or not NAME.fullmatch(name):
            return None
        source = self.source / name
        if not source.is_file():
            return None
        target = self.cache / str(width) / (name.rsplit('.', 1)[0].lower() + '.webp')
        if target.is_file():
            return target
        with self.lock:
            lock = self.busy.setdefault(target, threading.Lock())
        with lock:
            if not target.is_file():
                self.make(source, target, width)
        with self.lock:
            self.busy.pop(target, None)
        return target

    @staticmethod
    def make(source, target, width):
        from PIL import Image, ImageOps
        target.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as image:
            image.draft('RGB', (width * 2, width * 2))  # JPEG: читаем сразу уменьшенным, быстрее и меньше памяти
            image = ImageOps.exif_transpose(image)
            alpha = image.mode in ('RGBA', 'LA', 'PA') or (image.mode == 'P' and 'transparency' in image.info)
            image = image.convert('RGBA' if alpha else 'RGB')
            image.thumbnail((width, width), Image.LANCZOS)
            temp = target.with_name(target.name + '.tmp')
            image.save(temp, 'WEBP', quality=82, method=4)
            temp.replace(target)
