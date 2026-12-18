"""Discover contiguous CommerceML series inside one completed delivery."""
import re

PART = re.compile(r'(import|offers)(?:0_([1-9][0-9]*))?\.xml', re.I)


def series(paths):
    groups = {'import': {}, 'offers': {}}
    for path in paths:
        match = PART.fullmatch(path.name)
        if not match:
            raise ValueError(f'Unexpected XML in catalog delivery: {path.name}')
        kind = match[1].lower()
        number = int(match[2] or 1)
        if number in groups[kind]:
            raise ValueError(f'Duplicate {kind} part {number}')
        groups[kind][number] = path
    for kind, parts in groups.items():
        if sorted(parts) != list(range(1, len(parts) + 1)) or not parts:
            raise ValueError(f'Missing {kind} part in full delivery')
    return {kind: [parts[n] for n in sorted(parts)] for kind, parts in groups.items()}


def category_for(kind, name, groups):
    label = (kind or name).lower().strip()
    if 'обручаль' in label or ('кольц' in label and any('обручаль' in g.lower() for g in groups)):
        return 'Обручальные'
    for prefixes, category in (
        (('кольц',), 'Кольца'), (('серьг',), 'Серьги'), (('цепь', 'цепоч'), 'Цепи'),
        (('браслет',), 'Браслеты'), (('подвес',), 'Подвесы'), (('колье', 'ожерель'), 'Колье'),
        (('крест', 'образок', 'икона'), 'Кресты и образки'), (('брошь', 'броши'), 'Броши'),
        (('ложка', 'вилка', 'чашка', 'кружка', 'подстаканник', 'солонка', 'столов'), 'Столовое серебро'),
        (('зажим', 'запонки', 'значок', 'булавка', 'бодичейн'), 'Аксессуары'),
        (('погремушка', 'ионизатор', 'шкатулка', 'ручка', 'подставка', 'набор'), 'Подарки'),
    ):
        if label.startswith(prefixes):
            return category
    return kind.strip() if kind and kind.strip() else 'Другие изделия'
