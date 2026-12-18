"""Inspect CommerceML without inventing a price, warehouse or model mapping."""
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath
import re
from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException
from xml.etree.ElementTree import ParseError

MAX_XML = 32 * 1024 * 1024
MAX_NODES = 500000  # The real 20 MiB catalogue contains 270,545 nodes.
ALLOWED = {'.xml', '.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}


class InvalidExchange(ValueError):
    pass


def safe_name(name):
    """A relative POSIX path, not a URL, drive path, dot path or script."""
    if not isinstance(name, str) or not name or len(name) > 240:
        raise InvalidExchange('Пустое или слишком длинное имя файла')
    if '\\' in name or ':' in name or '%' in name or any(ord(c) < 32 for c in name):
        raise InvalidExchange('Недопустимое имя файла')
    parts = name.split('/')
    if any(not p or p in ('.', '..') or p.startswith('.') for p in parts):
        raise InvalidExchange('Недопустимый путь файла')
    if PurePosixPath(name).suffix.lower() not in ALLOWED:
        raise InvalidExchange('Разрешены XML и фотографии; ZIP распаковывает тестовый клиент')
    return name


def local(tag):
    return tag.rsplit('}', 1)[-1]


def children(node, name):
    return [c for c in node if local(c.tag) == name]


def child(node, name):
    return next(iter(children(node, name)), None)


def text(node, name, default=''):
    c = child(node, name)
    return (c.text or '').strip() if c is not None else default


def tree(node):
    """Retain properties, identifiers, currencies, units and unknown extensions."""
    result = {'tag': local(node.tag)}
    if node.attrib:
        result['attributes'] = dict(node.attrib)
    if (node.text or '').strip():
        result['text'] = node.text.strip()
    if len(node):
        result['children'] = [tree(c) for c in node]
    return result


def number(value, field):
    if not re.fullmatch(r'-?\d+(?:[.,]\d+)?', value):
        raise InvalidExchange('Некорректное число в поле ' + field)
    try:
        value = Decimal(value.replace(',', '.'))
    except InvalidOperation as exc:
        raise InvalidExchange('Некорректное число') from exc
    if not value.is_finite() or abs(value) > Decimal('1e15'):
        raise InvalidExchange('Число вне допустимого диапазона')
    # Preserve decimal precision. Interpretation belongs to the configured adapter.
    return format(value, 'f')


def properties(node):
    result = {}
    for container, item in [('ЗначенияРеквизитов', 'ЗначениеРеквизита'),
                            ('ХарактеристикиТовара', 'ХарактеристикаТовара'),
                            ('ЗначенияСвойств', 'ЗначенияСвойства')]:
        box = child(node, container)
        if box is not None:
            for prop in children(box, item):
                key = text(prop, 'Наименование') or text(prop, 'Ид')
                if key:
                    result.setdefault(key, []).extend((v.text or '').strip() for v in children(prop, 'Значение'))
    return result


def record(node, offer=False):
    identity = text(node, 'Ид')
    if not identity or len(identity) > 1024:
        raise InvalidExchange('У товара / предложения отсутствует корректный Ид')
    result = {'id': identity, 'name': text(node, 'Наименование'),
              'article': text(node, 'Артикул'), 'properties': properties(node),
              'deleted': text(node, 'Статус').lower() == 'удален' or
                         text(node, 'ПометкаУдаления').lower() == 'true',
              'source': tree(node)}
    result['images'] = [c.text.strip() for c in children(node, 'Картинка') if (c.text or '').strip()]
    if offer:
        prices = child(node, 'Цены')
        if prices is not None:
            result['prices'] = []
            for price in children(prices, 'Цена'):
                entry = {'typeId': text(price, 'ИдТипаЦены'),
                         'amount': number(text(price, 'ЦенаЗаЕдиницу'), 'ЦенаЗаЕдиницу'),
                         'currency': text(price, 'Валюта'),
                         'unit': text(price, 'Единица'), 'ratio': text(price, 'Коэффициент', '1')}
                result['prices'].append(entry)
        quantity = text(node, 'Количество', None)
        if quantity is not None:
            result['quantity'] = number(quantity, 'Количество')
        stocks = []
        for warehouse in node.iter():
            if local(warehouse.tag) == 'Склад' and 'КоличествоНаСкладе' in warehouse.attrib:
                stocks.append({'warehouseId': warehouse.get('ИдСклада', ''),
                               'quantity': number(warehouse.get('КоличествоНаСкладе'), 'КоличествоНаСкладе')})
        if stocks:
            if any(not s['warehouseId'] for s in stocks):
                raise InvalidExchange('У остатка не указан ИдСклада')
            result['stocks'] = stocks
    return result


def parse_xml(data):
    if not data or len(data) > MAX_XML:
        raise InvalidExchange('XML пуст или превышает лимит 32 МиБ')
    try:
        root = fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (DefusedXmlException, ParseError, ValueError, LookupError) as exc:
        raise InvalidExchange('Некорректный XML; DTD и сущности запрещены') from exc
    if local(root.tag) != 'КоммерческаяИнформация':
        raise InvalidExchange('Ожидается CommerceML: корень КоммерческаяИнформация')
    version = root.get('ВерсияСхемы', '')
    if not version.startswith('2.'):
        raise InvalidExchange('Поддерживается CommerceML 2.x; нужна версия схемы в XML')
    stack, count = [(root, 0)], 0
    while stack:
        node, depth = stack.pop(); count += 1
        if depth > 80 or count > MAX_NODES:
            raise InvalidExchange('Превышен лимит сложности XML')
        stack.extend((c, depth + 1) for c in node)
    report = {'version': version, 'createdAt': root.get('ДатаФормирования'),
              'mode': 'receive-and-validate', 'published': False,
              'catalogs': [], 'offerPackages': [], 'classifiers': [], 'warnings': []}
    for section in root:
        tag = local(section.tag)
        if tag == 'Классификатор':
            report['classifiers'].append(tree(section))
        elif tag in ('Каталог', 'ПакетПредложений'):
            offer = tag == 'ПакетПредложений'
            box = child(section, 'Предложения' if offer else 'Товары')
            if box is None:
                raise InvalidExchange('Нет контейнера Товары / Предложения')
            delta = section.get('СодержитТолькоИзменения')
            if delta is not None and delta.lower() not in ('true', 'false'):
                raise InvalidExchange('Некорректный признак СодержитТолькоИзменения')
            if delta is None:
                report['warnings'].append('Не указан полный/частичный состав пакета; удаление отсутствующих позиций запрещено')
            items = [record(n, offer) for n in children(box, 'Предложение' if offer else 'Товар')]
            if len({r['id'] for r in items}) != len(items):
                raise InvalidExchange('Повторные Ид внутри одного пакета')
            package = {'id': text(section, 'Ид'), 'catalogId': text(section, 'ИдКаталога'),
                       'changesOnly': None if delta is None else delta.lower() == 'true',
                       'records': items,
                       'metadata': [tree(c) for c in section if c is not box]}
            report['offerPackages' if offer else 'catalogs'].append(package)
        else:
            report['warnings'].append('Не распознан раздел: ' + tag)
    if not (report['catalogs'] or report['offerPackages'] or report['classifiers']):
        raise InvalidExchange('Нет поддерживаемых разделов каталога; это не пакет каталога CommerceML')
    report['counts'] = {
        'products': sum(len(p['records']) for p in report['catalogs']),
        'offers': sum(len(p['records']) for p in report['offerPackages']),
        'classifiers': len(report['classifiers'])}
    report['warnings'].append('Приём и проверка завершены. Витрина не изменена: требуется настройка соответствий и публикации')
    return report
