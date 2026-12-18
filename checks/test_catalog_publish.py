import json
from pathlib import Path
import tempfile
import unittest
from PIL import Image, ImageDraw
from integration.publish_catalog import make_plan, publish, white_product_shot, PRICE_ID, WAREHOUSES

class PublicationTests(unittest.TestCase):
    def test_weave_filter_families(self):
        from integration.publish_catalog import weave_filter
        self.assertEqual(weave_filter([['Вид плетения','Панцирная']]),'Панцирное')
        self.assertEqual(weave_filter([['Вид плетения','Двойная панцирная']]),'Двойное панцирное')
        self.assertEqual(weave_filter([['Вид плетения','Двойная спираль']]),'Двойная спираль')
        self.assertEqual(weave_filter([['Вид плетения','Love легковес']]),'Love')
        self.assertEqual(weave_filter([['Вид плетения','Якорная с алм. огр']]),'Якорное')
        self.assertEqual(weave_filter([['Вид плетения','Четверной» «Бисмарк']]),'Четверной бисмарк')
        self.assertEqual(weave_filter([['Вид плетения','Декор']]),'')
        self.assertEqual(weave_filter([['Проба металла','585']]),'')
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.catalog='''<КоммерческаяИнформация ДатаФормирования="2026-11-13"><Классификатор><Свойства><Свойство><Ид>ор_Размер</Ид><Наименование>Размер</Наименование></Свойство><Свойство><Ид>5407d24a-71aa-11eb-8100-6045cb8ae723</Ид><Наименование>Цвет металла</Наименование><ВариантыЗначений><Справочник><ИдЗначения>white</ИдЗначения><Значение>Белое золото</Значение></Справочник></ВариантыЗначений></Свойство></Свойства></Классификатор><Каталог СодержитТолькоИзменения="false"><Ид>catalog</Ид><Товары><Товар><Ид>fixture-ring-1</Ид><Наименование>Кольцо</Наименование><Артикул>TEST</Артикул><Картинка>import_files/test.jpg</Картинка><ЗначенияСвойств><ЗначенияСвойства><Ид>ор_Размер</Ид><Значение>17,50</Значение></ЗначенияСвойства><ЗначенияСвойства><Ид>5407d24a-71aa-11eb-8100-6045cb8ae723</Ид><Значение>white</Значение></ЗначенияСвойства></ЗначенияСвойств></Товар><Товар><Ид>fixture-missing-offer</Ид></Товар></Товары></Каталог></КоммерческаяИнформация>'''
        self.offers=f'''<КоммерческаяИнформация><ПакетПредложений СодержитТолькоИзменения="false"><ИдКаталога>catalog</ИдКаталога><Предложения><Предложение><Ид>fixture-ring-1</Ид><Цены><Цена><ИдТипаЦены>{PRICE_ID}</ИдТипаЦены><ЦенаЗаЕдиницу>12345.50</ЦенаЗаЕдиницу><Валюта>RUB</Валюта><Коэффициент>1</Коэффициент></Цена></Цены><Количество>2</Количество><Склад ИдСклада="{WAREHOUSES[2][0]}" КоличествоНаСкладе="2"/></Предложение></Предложения></ПакетПредложений></КоммерческаяИнформация>'''
    def plan(self):
        (self.path/'import0_1.xml').write_text(self.catalog)
        (self.path/'offers0_1.xml').write_text(self.offers)
        return make_plan(self.path)
    def test_prices_stock_and_identifiers_are_exact(self):
        p=self.plan(); self.assertEqual(len(p['products']),1)
        self.assertEqual(p['meta']['omittedWithoutOffers'],1)
        self.assertEqual(p['products'][0]['m'],'Белое золото')
        self.assertEqual(p['products'][0]['p'],12345.5)
        self.assertEqual(p['offers'][0]['size'],'17.5')
        self.assertEqual(p['offers'][0]['stock'],[0,0,2,0])
        self.assertEqual(p['offers'][0]['id'],'fixture-ring-1')
        self.assertEqual(self.plan(),p)
    def test_full_zero_stock_is_retained(self):
        self.offers=self.offers.replace('>2<','>0<').replace('НаСкладе="2"','НаСкладе="0"')
        p=self.plan(); self.assertEqual(len(p['products']),1); self.assertEqual(p['meta']['inStock'],0)
    def test_ranges_and_unsized_records(self):
        self.catalog=self.catalog.replace('17,50','16,5-18,0')
        self.assertEqual(self.plan()['offers'][0]['size'],'16.5–18')
        self.catalog=self.catalog.replace('16,5-18,0','б/р')
        p=self.plan(); self.assertEqual(p['offers'][0]['size'],'');self.assertEqual(p['products'][0]['sizeGrid'],[])
    def test_delta_refused(self):
        self.offers=self.offers.replace('"false"','"true"')
        with self.assertRaisesRegex(ValueError,'complete'): self.plan()
    def test_unknown_warehouse_and_total_mismatch_refused(self):
        original=self.offers
        self.offers=self.offers.replace(WAREHOUSES[2][0],'unknown')
        with self.assertRaisesRegex(ValueError,'warehouse'): self.plan()
        self.offers=original.replace('Количество>2','Количество>3')
        with self.assertRaisesRegex(ValueError,'total'): self.plan()
    def test_path_traversal_and_entities_refused(self):
        self.catalog=self.catalog.replace('import_files/test.jpg','../test.jpg')
        with self.assertRaises(ValueError): self.plan()
    def test_incompatible_price_and_catalog_refused(self):
        original=self.offers
        for invalid in [original.replace('RUB','USD'),original.replace('12345.50','0'),original.replace('>catalog<','>other<')]:
            self.offers=invalid
            with self.assertRaises(ValueError): self.plan()
    def test_white_home_photo_requires_background_and_visible_product(self):
        path = self.path / 'sample.png'
        for background, expected in [('white', True), ('#eeeae4', False)]:
            photo = Image.new('RGB', (160, 160), background)
            ImageDraw.Draw(photo).ellipse((45, 45, 115, 115), outline='#777777', width=8)
            photo.save(path)
            self.assertEqual(white_product_shot(path), expected)
        photo = Image.new('RGB', (160, 160), 'white')
        photo.save(path)
        self.assertFalse(white_product_shot(path))
        ImageDraw.Draw(photo).line((0, 140, 159, 20), fill='#905519', width=8)
        photo.save(path)
        self.assertTrue(white_product_shot(path, chain_closeup=True))

    def test_publication_is_atomic_and_requires_images(self):
        p=self.plan(); target=self.path/'preview';target.mkdir(); data=target/'data.js'; data.write_text('previous')
        with self.assertRaises(ValueError): publish(p,target)
        self.assertEqual(data.read_text(),'previous')
        photo=target/'assets/1c/import_files/test.jpg';photo.parent.mkdir(parents=True);photo.write_bytes(b'fixture')
        publish(p,target)
        self.assertIn('window.UM_CATALOG_SOURCE',data.read_text())
        self.assertNotIn('password',data.read_text())

if __name__=='__main__': unittest.main()
