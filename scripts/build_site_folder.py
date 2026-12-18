"""Собрать отдельную папку со всем, что нужно для работы сайта.

    python3 scripts/build_site_folder.py            # site/ — рабочий комплект: код, витрина, каталог, данные
    python3 scripts/build_site_folder.py --public   # копия без секретов и рабочих данных (код, документация, тесты)

Крупные файлы (фото каталога, кэш выгрузки 1С) копируются клонами APFS: место на диске почти не занимают.
"""
import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JUNK = shutil.ignore_patterns('__pycache__', '*.pyc', '.DS_Store', '*.log', '*.pid', '*.lock')
PREVIEW_SKIP = {'catalog-review.html', 'photo-mask-review.html', 'photo-review.html', 'font-pairings.html', 'screens', 'data.js.gz',
                'font-comparison-20261104', 'font-comparison-20261105', 'font-comparison-top-20261105', '.DS_Store'}
ASSET_SKIP = {'1c', 'catalog-details', 'products-hires-cutout', 'products-hires-original', 'products-cutout', '.DS_Store'}
# Рабочие данные сервера: база магазина и контента, состояние выгрузки из 1С, доступ к FTP.
PRIVATE = ['customer', 'auto-catalog', 'catalog-ftp', 'image-cache', 'ftp-source.json', '1c-credentials.json', '1c-catalog-plan.json']


def clone(source, target):
    """Копия-клон APFS (cp -c); если том не поддерживает клоны — обычное копирование."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if subprocess.run(['cp', '-cRp', str(source), str(target)], capture_output=True).returncode:
        (shutil.copytree if source.is_dir() else shutil.copy2)(source, target)


def main():
    args = argparse.ArgumentParser(); args.add_argument('--public', action='store_true'); args.add_argument('--target'); args = args.parse_args()
    target = Path(args.target) if args.target else ROOT / ('site-public' if args.public else 'site')
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for name in ['customer', 'integration', 'scripts', 'checks', 'content', 'docs']:
        shutil.copytree(ROOT / name, target / name, ignore=JUNK)
    preview = target / 'preview'; preview.mkdir()
    for item in (ROOT / 'preview').iterdir():
        if item.name in PREVIEW_SKIP or item.name == 'assets' or (args.public and item.name == 'data.js'):
            continue
        (shutil.copytree if item.is_dir() else shutil.copy2)(item, preview / item.name, **({'ignore': JUNK} if item.is_dir() else {}))
    (preview / 'assets').mkdir()
    for item in (ROOT / 'preview' / 'assets').iterdir():
        if item.name not in ASSET_SKIP:
            (shutil.copytree if item.is_dir() else shutil.copy2)(item, preview / 'assets' / item.name, **({'ignore': JUNK} if item.is_dir() else {}))
    if not args.public:
        # Снимок каталога из 1С: данные, характеристики и фото товаров.
        clone(ROOT / 'preview' / 'data.js', preview / 'data.js')
        if (ROOT / 'preview' / 'data.js.gz').exists():
            clone(ROOT / 'preview' / 'data.js.gz', preview / 'data.js.gz')
        clone(ROOT / 'preview' / 'assets' / 'catalog-details', preview / 'assets' / 'catalog-details')
        clone(ROOT / 'preview' / 'assets' / '1c' / 'media', preview / 'assets' / '1c' / 'media')
        private = target / '.local'; private.mkdir(mode=0o700)
        for name in PRIVATE:
            if (ROOT / '.local' / name).exists():
                clone(ROOT / '.local' / name, private / name)
    (target / 'requirements.txt').write_text('# Python 3.12\nwaitress==3.0.2\ndefusedxml==0.7.1\nPillow>=11.0,<14\n')
    shutil.copy2(ROOT / '.gitignore', target / '.gitignore') if (ROOT / '.gitignore').exists() else None
    readme = ROOT / 'scripts' / 'SITE-README.md'
    if readme.exists():
        shutil.copy2(readme, target / 'README.md')
    size = subprocess.run(['du', '-sh', str(target)], capture_output=True, text=True).stdout.split('\t')[0]
    print('Built', target, '·', size, '(клоны APFS считаются по полному размеру, реально место почти не занято)' if not args.public else '')


if __name__ == '__main__':
    main()
