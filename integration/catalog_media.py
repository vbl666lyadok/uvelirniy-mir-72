"""Read a local, complete delivery. Only referenced image members are decompressed."""
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from PIL import Image, UnidentifiedImageError
from .catalog_parts import PART, series
from .exchange.parser import MAX_XML, safe_name
from .publish_catalog import MISSING_PHOTO

MAX_IMAGE = 64 * 1024**2


class Media:
    def __init__(self, directory, archive=None, entries=None):
        self.root = directory
        self.archive = archive
        self.entries = entries or {}

    def read(self, name):
        safe_name(name)
        if self.archive:
            entry = self.entries.get(name)
            if not entry:
                return None
            if not 0 < entry.file_size <= MAX_IMAGE:
                raise ValueError('Invalid image size: ' + name)
            return self.archive.read(entry)
        path = self.root / name
        if not path.is_file():
            return None
        if path.is_symlink() or not path.resolve().is_relative_to(self.root) or path.stat().st_size > MAX_IMAGE:
            raise ValueError('Invalid photo path or size: ' + name)
        return path.read_bytes()


@contextmanager
def open_delivery(source, scratch):
    if source.is_dir():
        yield source, Media(source)
        return
    with ZipFile(source) as archive, TemporaryDirectory(dir=scratch) as directory:
        xml = Path(directory)
        members = [e for e in archive.infolist() if not e.is_dir()]
        prefixes = {e.filename.rpartition('/')[0] for e in members if PART.fullmatch(Path(e.filename).name)}
        if len(prefixes) != 1:
            raise ValueError('Expected a single catalog directory in ZIP')
        prefix = prefixes.pop()
        prefix = prefix + '/' if prefix else ''
        entries = {}
        for entry in members:
            if not entry.filename.startswith(prefix):
                continue
            name = entry.filename[len(prefix):]
            if PART.fullmatch(name):
                if not 0 < entry.file_size <= MAX_XML or (xml/name).exists():
                    raise ValueError('Invalid or duplicate XML: ' + name)
                (xml/name).write_bytes(archive.read(entry))
            elif name.startswith('import_files/'):
                if name in entries:
                    raise ValueError('Duplicate archive photo: ' + name)
                entries[name] = entry
        series(xml.glob('*.xml'))
        yield xml, Media(xml, archive, entries)


def prepare_media(raw, media, preview, cached, fallback=None, archive_media=None):
    folder = preview / 'assets/1c/media'
    folder.mkdir(parents=True, exist_ok=True)
    for directory in (preview/'assets', folder.parent, folder):
        directory.chmod(0o755)
    mapping, hashes, warnings = {}, {}, []
    verified = set()
    previous_valid = set(cached.values())
    for name in raw['images']:
        data = media.read(name)
        if data is None and archive_media is not None:
            data = archive_media.read(name)
        if data is None and name in cached and (preview/cached[name]).is_file():
            cache_path = preview/cached[name]
            data = cache_path.read_bytes()
            if sha256(data).hexdigest() != cache_path.stem:
                data = None
        if data is None and fallback:
            data = Media(Path(fallback).resolve()).read(name)
        if data is None:
            warnings.append({'file': name, 'reason': 'missing'})
            continue
        digest = sha256(data).hexdigest()
        relative = 'assets/1c/media/' + digest + Path(name).suffix.lower()
        if relative not in verified:
            if relative not in previous_valid:
                try:
                    with Image.open(BytesIO(data)) as img:
                        if img.width*img.height > 50_000_000:
                            raise ValueError('Photo pixel limit')
                        img.load()
                except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
                    warnings.append({'file': name, 'reason': type(exc).__name__})
                    continue
            dest = preview/relative
            if not dest.exists() or sha256(dest.read_bytes()).hexdigest() != digest:
                tmp = dest.with_suffix('.tmp')
                tmp.write_bytes(data)
                tmp.chmod(0o644)
                os.replace(tmp, dest)
            verified.add(relative)
        mapping[name] = relative
        hashes[relative.removeprefix('assets/1c/')] = digest
    if raw['images'] and not mapping:
        raise ValueError('No usable product photo in delivery')
    for p in raw['products']:
        detail = raw['details'][p['id']]
        original_main = p['img'].removeprefix('assets/1c/')
        if original_main not in mapping:
            p['noMainPhotoEvidence'] = True
        photos = [mapping[name] for src in detail['photos']
                  if (name := src.removeprefix('assets/1c/')) in mapping]
        detail['photos'] = detail['photoOriginals'] = photos or [MISSING_PHOTO]
        p['img'] = detail['photos'][0]
    return mapping, hashes, warnings


def measure_photo(path):
    """White border share, size and a 256-bit shape hash of one photo.

    The hash is taken from the object cropped out of its background, so the
    same shot at another size or margin gives (almost) the same bits.
    """
    with Image.open(path) as img:
        width, height = img.size
        img.draft('RGB', (512, 512))
        rgba = img.convert('RGBA')
    canvas = Image.new('RGBA', rgba.size, (255, 255, 255, 255))
    canvas.alpha_composite(rgba)  # transparent backgrounds show white on the site
    small = canvas.convert('RGB').resize((64, 64))
    px = small.load()
    ring = [px[x, y] for x in range(64) for y in range(64) if min(x, y) < 2 or max(x, y) > 61]
    white = sum(min(p) >= 235 and max(p) - min(p) <= 18 for p in ring) / len(ring)
    gray = canvas.convert('L')
    box = gray.point(lambda v: 255 if v < 232 else 0).getbbox() or (0, 0, *gray.size)
    crop = gray.crop(box)
    side = max(crop.size)
    square = Image.new('L', (side, side), 255)
    square.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
    cells = square.resize((17, 16)).load()
    bits = 0
    for row in range(16):
        for col in range(16):
            bits = bits << 1 | (cells[col, row] > cells[col + 1, row])
    return {'white': round(white, 3), 'pixels': width * height,
            'bytes': Path(path).stat().st_size, 'shape': format(bits, '064x')}


class PhotoInfo:
    """Lazily measured photo traits, cached by content digest in the state folder."""

    def __init__(self, preview, cache_file):
        self.preview, self.cache_file = Path(preview), Path(cache_file)
        self.cache = json.loads(self.cache_file.read_text()) if self.cache_file.is_file() else {}
        self.dirty = False

    def __call__(self, relative):
        digest = Path(relative).stem
        cached = self.cache.get(digest, False)
        if cached is False or (cached and 'shape' not in cached):
            try:
                self.cache[digest] = measure_photo(self.preview / relative)
            except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
                self.cache[digest] = None
            self.dirty = True
        return self.cache[digest]

    def save(self):
        if self.dirty:
            tmp = self.cache_file.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.cache, separators=(',', ':')))
            os.replace(tmp, self.cache_file)
            self.dirty = False
