from copy import deepcopy
import unittest
from checks.test_model_groups import GroupingTests
from integration.auto_models import automatic_registry, clean_title, title_match, canonical_title
from integration.catalog_duplicates import (assay_compatible, choose_clasp, choose_maker, choose_stone,
                                            choose_style, settle_inserts)
from integration.model_groups import norm, prioritize_photos

class AutoModelsTests(GroupingTests):
    def auto(self, plan=None, registry=None, hashes=None):
        return automatic_registry(plan or self.plan,registry or {'version':1,'groups':[]},hashes or self.hashes)
    def test_names_sizes_and_offer_conservation(self):
        self.plan['products'][1]['n']='Кольцо Collection'
        self.plan['products'][2]['n']='Кольцо Наследие'
        for o in self.plan['offers']: o['size']='17'
        out,reg,report=self.auto()
        self.assertEqual(len(out['products']),1)
        self.assertEqual(out['products'][0]['n'],'Кольцо')
        self.assertEqual([o['id'] for o in out['offers']],[o['id'] for o in self.plan['offers']])
        self.assertEqual(out['products'][0]['st'],[3,0,0,0])
        self.assertEqual(out['products'][0]['p'],101)
        self.assertEqual(report['cardsAfter'],1)
    def test_same_article_different_material_or_stones_stays_separate(self):
        p=deepcopy(self.plan);p['products'][0]['modelIdentity']['Цвет металла']='different'
        self.assertEqual(len(self.auto(p)[0]['products']),2)
        # Owner rules 01.12.2026: one article and name, another manufacturer,
        # main stone or full-insert text.
        for key in ['Производитель','Вставка','Вставка (Полный)']:
            p=deepcopy(self.plan);p['products'][0]['modelIdentity'][key]='different'
            self.assertEqual(len(self.auto(p)[0]['products']),1)
    def test_title_semantics_cannot_be_deleted(self):
        self.plan['products'][0]['n']='Кольцо с синтетическим алмазом'
        self.plan['products'][1]['n']='Кольцо с природным алмазом'
        self.plan['products'][2]['n']='Кольцо'
        self.assertEqual(len(self.auto()[0]['products']),3)
        self.assertIn('синтетическим',clean_title(self.plan['products'][0]['n']))
    def test_no_article_or_photo_no_merge(self):
        for p in self.plan['products']:p['modelIdentity']['article']=''
        self.assertEqual(len(self.auto()[0]['products']),3)
        for p in self.plan['products']:p['modelIdentity']['article']='r'
        hashes={k:k for k in self.hashes}
        self.assertEqual(len(self.auto(hashes=hashes)[0]['products']),3)
    def test_automatic_new_members_and_idempotence(self):
        out,reg,_=self.auto()
        p=deepcopy(self.plan['products'][0]);p.update(id='1c-new',sourceId='new',n='Кольцо sale')
        self.plan['products'].append(p);self.plan['details'][p['id']]=deepcopy(self.plan['details']['1c-source-0'])
        o=deepcopy(self.plan['offers'][0]);o.update(id='new',modelId='1c-new');self.plan['offers'].append(o)
        after,new_reg,_=self.auto(registry=reg)
        self.assertEqual(after['products'][0]['id'],out['products'][0]['id'])
        self.assertEqual(len(after['offers']),4)
        again,same_reg,_=self.auto(registry=new_reg)
        self.assertEqual(after,again);self.assertEqual(new_reg,same_reg)
    def test_old_models_redirect_when_combined(self):
        reg={'version':1,'groups':[
            dict(modelId='model-a',sourceIds=['source-0','absent-a'],identity=self.signature),
            dict(modelId='model-b',sourceIds=['source-1','absent-b'],identity=self.signature)]}
        out,new_reg,_=self.auto(registry=reg)
        self.assertEqual(out['aliases']['model-b'],'model-a')
        self.assertEqual(out['aliases']['1c-absent-b'],'model-a')
        self.assertEqual(self.auto(registry=new_reg)[0],out)
    def test_changed_identity_detaches_without_corrupting_old_model(self):
        original=deepcopy(self.plan)
        _,reg,_=self.auto()
        self.plan['products'][0]['modelIdentity']['Цвет металла']='Красное золото'
        out,_,report=self.auto(registry=reg)
        self.assertEqual(len(out['products']),2)
        self.assertEqual(out['offers'][0]['modelId'],'1c-source-0')
        self.assertTrue(any(e['type']=='identity_changed' for e in report['events']))
        # A changed main stone detaches from the remembered model, but the card
        # stays whole under the owner's same-article-and-name rule.
        original['products'][0]['modelIdentity']['Вставка']='Рубин'
        out,_,report=self.auto(original,reg)
        self.assertEqual(len(out['products']),1)
        self.assertTrue(any(e['type']=='identity_changed' for e in report['events']))
    def test_woven_length_and_weight_family(self):
        articles = ['61045141440', '61030141445', '61045141445']
        for product, offer, article in zip(self.plan['products'], self.plan['offers'], articles):
            product.update(c='Цепи', n='Цепь, плетение якорное', art=article)
            product['modelIdentity'].update(article=article, kind='цепь', Производитель='ооо "бронницкий ювелирный завод"')
            offer.update(size=article[-2:], article=article)
        hashes = {key: key for key in self.hashes}
        out, registry, _ = self.auto(hashes=hashes)
        self.assertEqual(len(out['products']), 1)
        family = out['products'][0]
        self.assertEqual(family['p'], 101)
        self.assertEqual(family['st'], [3, 0, 0, 0])
        self.assertEqual(out['offers'], [dict(o, modelId=family['id']) for o in self.plan['offers']])
        for product in self.plan['products']:
            self.assertEqual(out['aliases'][product['id']], family['id'])
            self.assertEqual(out['details'][family['id']]['variantPhotos'][product['sourceId']], product['img'])
        self.assertEqual(self.auto(registry=registry, hashes=hashes)[:2], (out, registry))
        for field, value in [('article', '61045141740'), ('Цвет металла', 'желтое золото'),
                             ('Производитель', 'другая фабрика'), ('Ширина', '4 мм')]:
            changed = deepcopy(self.plan)
            changed['products'][0]['modelIdentity'][field] = value
            self.assertEqual(len(self.auto(changed, registry, hashes)[0]['products']), 2)
        changed = deepcopy(self.plan)
        changed['offers'][0]['size'] = '55'
        self.assertEqual(len(self.auto(changed, registry, hashes)[0]['products']), 2)
        changed['products'] = changed['products'][1:2]
        changed['offers'] = changed['offers'][1:2]
        after = self.auto(changed, registry, hashes)[0]
        self.assertEqual(after['products'][0]['id'], family['id'])
        self.assertEqual(after['products'][0]['st'], [1, 0, 0, 0])

    def test_duplicate_cards_with_partial_1c_properties(self):
        for card in self.plan['products']:
            card['modelIdentity'].update(article='81040022740', kind='цепь')
            card.update(n='Цепь из серебра, плетение Сингапур', c='Цепи')
        sparse = self.plan['products'][0]['modelIdentity']
        sparse.update(Производитель='', Вставка='', **{'Вставка (Полный)': '', 'property:Диаметр': '0,40'})
        full, registry, _ = self.auto()
        self.assertEqual(len(full['products']), 1)
        self.assertEqual(full['aliases']['1c-source-0'], full['products'][0]['id'])
        again, reg2, _ = self.auto(registry=registry)
        self.assertEqual((again, reg2), (full, registry))
        # Owner rule 01.12.2026: distinct manufacturers of one article and name
        # share a card; the page lists both firms.
        self.plan['products'][2]['modelIdentity']['Производитель'] = 'Другая фабрика'
        for card, maker in zip(self.plan['products'], ['', 'Фабрика', 'Другая фабрика']):
            self.plan['details'][card['id']]['specs'] = [['Производитель', maker]] if maker else []
        merged = self.auto()[0]
        self.assertEqual(len(merged['products']), 1)
        specs = dict(merged['details'][merged['products'][0]['id']]['specs'])
        self.assertEqual(specs['Производитель'], 'Другая фабрика, Фабрика')
        # Another weave in the name still separates the article (a clasp or
        # diameter is a choice; a weave property contradicting the name is not).
        changed = deepcopy(self.plan)
        changed['products'][1]['modelIdentity']['property:Вид плетения'] = 'якорная'
        changed['products'][1]['n'] = 'Цепь из серебра, плетение якорное'
        self.assertGreater(len(self.auto(changed)[0]['products']), 1)
        changed = deepcopy(self.plan)
        changed['products'][1]['modelIdentity']['property:Застежка'] = 'английская'
        changed['products'][2]['modelIdentity']['property:Застежка'] = 'петля'
        self.assertEqual(len(self.auto(changed)[0]['products']), 1)

    def test_stone_measurements_are_per_offer(self):
        for idx, card in enumerate(self.plan['products']):
            grade = ['1 бр кр 57-0,45 3/7 А', '1 бр кр 57-0,49 3/6 А', '1 рубин'][idx]
            card['modelIdentity']['Вставка (Полный)'] = grade
            self.plan['details'][card['id']]['specs'] = [['Вставка (Полный)', grade]]
        # A diamond and a ruby of one article and name: one card, inserts listed (rule 7).
        full, _, _ = self.auto()
        self.assertEqual(len(full['products']), 1)
        first = full['details'][full['aliases']['1c-source-0']]
        self.assertNotIn('variantInserts', first)
        self.assertEqual(dict(first['specs'])['Вставка (Полный)'],
                         '1 бр кр 57-0,45 3/7 А, 1 бр кр 57-0,49 3/6 А, 1 рубин')
        # Two diamond grades alone stay per instance.
        two = deepcopy(self.plan)
        two['products'][2]['modelIdentity']['Вставка (Полный)'] = '1 бр кр 57-0,45 3/7 А'
        two['details']['1c-source-2']['specs'] = [['Вставка (Полный)', '1 бр кр 57-0,45 3/7 А']]
        detail = self.auto(two)[0]['details']
        detail = detail[self.auto(two)[0]['aliases']['1c-source-1']]
        self.assertEqual(detail['variantInserts']['source-1'], '1 бр кр 57-0,49 3/6 А')
        self.assertNotIn('Вставка (Полный)', dict(detail['specs']))

    def test_shared_main_photo_across_articles_and_categories(self):
        for label, card in zip(['A-01', 'A-02', 'A-03'], self.plan['products']):
            card['modelIdentity']['article'] = label
        self.plan['products'][2]['c'] = 'Броши'
        out, registry, _ = self.auto()
        self.assertEqual(len(out['products']), 2)
        initial = out['aliases']['1c-source-0']
        reduced = deepcopy(self.plan)
        reduced['products'] = reduced['products'][1:]
        reduced['offers'] = reduced['offers'][1:]
        out, _, _ = self.auto(reduced, registry)
        self.assertEqual(out['aliases']['1c-source-1'], initial)
        self.assertEqual(out['aliases']['1c-source-0'], initial)

    def test_weave_agreement_joins_lengths_but_keeps_other_designs(self):
        articles = ['11100140960', '11100140950', '11100141750']
        names = ['якорная .', 'якорное', 'якорный']
        for card, offer, article, weave in zip(self.plan['products'], self.plan['offers'], articles, names):
            card.update(n='Цепь, плетение ' + weave, c='Цепи', art=article)
            card['modelIdentity'].update(article=article, kind='цепь', Вставка='',
                                         **{'property:Вид плетения': weave.rstrip(' .'), 'property:Диаметр': '1,00'})
            offer.update(article=article, size=article[-2:])
        out, registry, _ = self.auto()
        model = out['aliases']['1c-source-0']
        self.assertEqual(out['aliases']['1c-source-1'], model)
        self.assertEqual([o['modelId'] for o in out['offers']], [model, model, '1c-source-2'])
        self.assertEqual(next(p['n'] for p in out['products'] if p['id'] == model), 'Цепь, плетение якорное')
        self.assertEqual(out, self.auto(registry=registry)[0])
        # Another thickness of the same series is chosen on the card (01.12.2026).
        changed = deepcopy(self.plan)
        changed['products'][1]['modelIdentity']['property:Диаметр'] = '0,80'
        self.assertEqual(len(self.auto(changed, registry)[0]['products']), 2)
        changed = deepcopy(self.plan)
        changed['products'][1]['n'] += ' с алмазной гранью'
        self.assertEqual(len(self.auto(changed, registry)[0]['products']), 3)

    def owner_case(self, values, specs, titles=None):
        """Three cards of one article with distinct photos, before any evidence merge."""
        plan = deepcopy(self.plan)
        for i, card in enumerate(plan['products']):
            card['modelIdentity'].update(values[i])
            card['n'] = (titles or ['Серьги из золота'] * 3)[i]
            card['s'] = specs[i].get('Вставка') or 'Вставка уточняется'
            plan['details'][card['id']]['specs'] = [[k, v] for k, v in specs[i].items() if v]
        return self.auto(plan, hashes={k: k for k in self.hashes})[0]

    def test_owner_rule_blank_and_no_stone_marks_merge_as_bk(self):
        marks = ['', 'Без камней', 'б/к']
        values = [{'Вставка': norm(m), 'Вставка (Полный)': norm(m), 'Производитель': 'фабрика'} for m in marks]
        specs = [{'Вставка': m, 'Вставка (Полный)': m, 'Производитель': 'Фабрика'} for m in marks]
        out = self.owner_case(values, specs)
        self.assertEqual(len(out['products']), 1)
        card = out['products'][0]
        detail = dict(out['details'][card['id']]['specs'])
        self.assertEqual((detail['Вставка'], detail['Вставка (Полный)']), ('б/к', 'б/к'))
        self.assertEqual(card['s'], 'Без вставок')
        self.assertNotIn('variantInserts', out['details'][card['id']])

    def test_owner_rule_manufacturers_and_longer_stone(self):
        makers = ['ООО ЮД "ЭСТЕТ"', 'ООО ЮД ЭСТЕТ*', '']
        stones = ['Сапфир', 'Сапфир г.т.', 'Сапфир']
        values = [{'Производитель': norm(m), 'Вставка': norm(s), 'Вставка (Полный)': norm('1 ' + s)}
                  for m, s in zip(makers, stones)]
        specs = [{'Производитель': m, 'Вставка': s, 'Вставка (Полный)': '1 ' + s} for m, s in zip(makers, stones)]
        out = self.owner_case(values, specs)
        self.assertEqual(len(out['products']), 1)
        card = out['products'][0]
        detail = out['details'][card['id']]
        self.assertEqual(dict(detail['specs'])['Производитель'], 'ООО ЮД "ЭСТЕТ"')
        self.assertEqual(dict(detail['specs'])['Вставка'], 'Сапфир г.т.')
        self.assertEqual(card['s'], 'Сапфир г.т.')
        self.assertEqual(dict(detail['specs'])['Вставка (Полный)'], '1 Сапфир г.т.')
        self.assertNotIn('variantInserts', detail)
        self.assertEqual(choose_stone(['Без камней', 'Фианит', '']), 'Фианит')
        self.assertEqual(choose_maker(['ИП Цветкова Ю.В.', 'ООО "ЮЗ "САНИС"', 'ООО "ЮЗ "САНИС"']),
                         'ООО "ЮЗ "САНИС", ИП Цветкова Ю.В.')

    def test_owner_rules_keep_other_cases_separate(self):
        base = {'Производитель': 'фабрика'}
        # Another name, or gold colours without «комбинированное», do not merge.
        out = self.owner_case([base] * 3, [{}] * 3, ['Серьги из золота', 'Серьги из золота с эмалью', 'Серьги-пусеты'])
        self.assertEqual(len(out['products']), 3)
        values = [dict(base, **{'Цвет металла': c}) for c in ('красное золото', 'белое золото', 'желтое золото')]
        self.assertEqual(len(self.owner_case(values, [{}] * 3)['products']), 3)
        values = [dict(base, **{'Цвет металла': c}) for c in ('серебро с золочением', 'серебро', 'серебро')]
        self.assertEqual(len(self.owner_case(values, [{}] * 3)['products']), 2)
        values = [dict(base, **{'property:Вид плетения': c}) for c in ('нонна', 'бисмарк', 'нонна')]
        self.assertEqual(len(self.owner_case(values, [{}] * 3)['products']), 2)
        values = [dict(base, **{'Проба металла': c}) for c in ('золото 585 пробы', 'серебро 925 пробы', 'золото 585 пробы')]
        self.assertEqual(len(self.owner_case(values, [{}] * 3)['products']), 2)
        self.assertEqual(choose_maker(['ООО "Империал"', 'ООО Империал*', 'ООО "ЮЗ "Кострома"']),
                         'ООО "Империал", ООО "ЮЗ "Кострома"')

    def test_owner_rules_assay_style_kind_and_plain_gold_name(self):
        # 1. «Ag 925 Au 585» absorbs «Серебро 925 пробы».
        assays = ['Ag 925 Au 585', 'Серебро 925 пробы', 'Серебро 925 пробы']
        out = self.owner_case([{'Проба металла': norm(a)} for a in assays], [{'Проба металла': a} for a in assays])
        self.assertEqual(len(out['products']), 1)
        self.assertEqual(dict(out['details'][out['products'][0]['id']]['specs'])['Проба металла'], 'Ag 925 Au 585')
        # 2. 585 and 750 gold are one card; the fineness is chosen on the card.
        assays = ['Золото 585 пробы', 'Золото 750 пробы', 'Золото 585 пробы']
        out = self.owner_case([{'Проба металла': norm(a)} for a in assays], [{'Проба металла': a} for a in assays])
        self.assertEqual(len(out['products']), 1)
        self.assertTrue(assay_compatible({'золото 585 пробы'}, {'золото 750 пробы'}))
        self.assertFalse(assay_compatible({'ag 925 au 585'}, {'золото 750 пробы'}))
        # 3. Style of most instances; a stray number never wins.
        styles = ['Висячие', 'Невеста', 'Висячие']
        out = self.owner_case([{'Стиль': norm(s)} for s in styles], [{'Стиль': s} for s in styles])
        self.assertEqual(len(out['products']), 1)
        self.assertEqual(dict(out['details'][out['products'][0]['id']]['specs'])['Стиль'], 'Висячие')
        self.assertEqual(choose_style(['2,5', 'Конго']), 'Конго')
        # 4. «Крест» and «Подвеска» of one article and name: one card in «Кресты и образки».
        plan = deepcopy(self.plan)
        for i, card in enumerate(plan['products']):
            card.update(n='Крест православный из золота', c=['Кресты и образки', 'Подвесы', 'Подвесы'][i])
            card['modelIdentity']['kind'] = ['крест', 'подвеска', 'подвеска'][i]
        out = self.auto(plan, hashes={k: k for k in self.hashes})[0]
        self.assertEqual([p['c'] for p in out['products']], ['Кресты и образки'])
        # 5. «из золота» matches «из красного золота» with the same metal property.
        out = self.owner_case([{}] * 3, [{}] * 3, ['Браслет из золота', 'Браслет из красного золота', 'Браслет из золота'])
        self.assertEqual([p['n'] for p in out['products']], ['Браслет из красного золота'])
        # A plain name between a white and a red one would decide arbitrarily: all stay apart.
        out = self.owner_case([{}] * 3, [{}] * 3, ['Браслет из белого золота', 'Браслет из красного золота', 'Браслет из золота'])
        self.assertEqual(len(out['products']), 3)

    def test_owner_rule_combined_gold_and_rhodium_silver(self):
        colours = ['Комбинированное золото', 'Красное золото', 'Белое золото']
        titles = ['Кольцо из комбинированного золота', 'Кольцо из красного золота', 'Кольцо из красного золота']
        values = [{'Цвет металла': norm(c)} for c in colours]
        out = self.owner_case(values, [{'Цвет металла': c} for c in colours], titles)
        self.assertEqual(len(out['products']), 1)
        card = out['products'][0]
        self.assertEqual((card['n'], card['m']), ('Кольцо из комбинированного золота', 'Комбинированное золото'))
        self.assertEqual(dict(out['details'][card['id']]['specs'])['Цвет металла'], 'Комбинированное золото')
        # Combined gold also renames «красного золота» when only the property said so.
        colours = ['Комбинированное золото', 'Красное золото', 'Красное золото']
        out = self.owner_case([{'Цвет металла': norm(c)} for c in colours], [{'Цвет металла': c} for c in colours],
                              ['Кольцо из красного золота с родированием'] * 3)
        self.assertEqual(out['products'][0]['n'], 'Кольцо из комбинированного золота с родированием')
        colours = ['Серебро', 'Серебро с родированием', 'Серебро']
        titles = ['Кольцо из серебра', 'Кольцо из серебра с родированием', 'Кольцо из серебра']
        out = self.owner_case([{'Цвет металла': norm(c)} for c in colours], [{'Цвет металла': c} for c in colours], titles)
        self.assertEqual(len(out['products']), 1)
        card = out['products'][0]
        self.assertEqual((card['n'], card['m']), ('Кольцо из серебра с родированием', 'Серебро'))
        self.assertEqual(dict(out['details'][card['id']]['specs'])['Цвет металла'], 'Серебро с родированием')

    def test_owner_rule_clasp_majority_and_priority(self):
        self.assertEqual(choose_clasp(['Английская', 'Петля']), 'Английская')
        self.assertEqual(choose_clasp(['Английская', 'Скоба']), 'Скоба')
        self.assertEqual(choose_clasp(['Конго', 'Роллы', 'Конго']), 'Конго')
        self.assertEqual(choose_clasp(['Английская'] * 7 + ['Зажим'] * 2 + ['Гвоздик']), 'Английская')
        self.assertEqual(choose_clasp(['Французская', 'Французская', 'Английская']), 'Французская')
        values = [{'property:Застежка': c} for c in ('английская', 'петля', 'английская')]
        out = self.owner_case(values, [{'Застежка': c} for c in ('Английская', 'Петля', 'Английская')])
        self.assertEqual(len(out['products']), 1)
        self.assertEqual(dict(out['details'][out['products'][0]['id']]['specs'])['Застежка'], 'Английская')

    def test_owner_rule_full_inserts(self):
        def shown(values):
            detail = {'specs': []}
            per = settle_inserts(detail, dict(enumerate(values)))
            return per, dict(detail['specs']).get('Вставка (Полный)')
        self.assertEqual(shown(['23 Фианит круг', 'Фианит', 'Фианит']), (None, 'Фианит'))
        self.assertEqual(shown(['Фианит', 'Фианит черный']), (None, 'Фианит черный'))
        per, _ = shown(['1 Жемчуг иск. -4,6 пресновод', '1 Жемчуг иск. -4,85 пресновод; Фианит -0,05'])
        self.assertEqual(per, {0: '1 Жемчуг иск. -4,6 пресновод; Фианит', 1: '1 Жемчуг иск. -4,85 пресновод; Фианит -0,05'})
        self.assertEqual(shown(['1 Алмаз синтет -0,4', '1 Бр * Кр-57-0,4 1/3 А']),
                         (None, '1 Алмаз синтет -0,4, 1 Бр * Кр-57-0,4 1/3 А'))
        self.assertEqual(shown(['', 'Без камней', 'б/к']), (None, 'б/к'))

    def test_white_background_and_best_quality_photo_lead(self):
        shape = lambda bits: format(bits, '064x')
        traits = {'a.jpg': dict(white=.4, pixels=10**6, bytes=9, shape=shape(0xf0f0 << 200)),
                  'b.jpg': dict(white=.99, pixels=600 * 600, bytes=4, shape=shape(0xffff << 100)),
                  'c.png': dict(white=1.0, pixels=10**6, bytes=400, shape=shape(0xffff << 100 | 0b111)),
                  'd.jpg': dict(white=.85, pixels=10**6, bytes=200, shape=shape(0xff << 20)),
                  'e.jpg': dict(white=1.0, pixels=225 * 225, bytes=3, shape=shape(0xabc << 40))}
        product = {'img': 'a.jpg'}
        detail = {'photos': ['a.jpg', 'b.jpg', 'd.jpg', 'c.png', 'e.jpg'],
                  'variantPhotos': {'x': 'a.jpg', 'y': 'b.jpg', 'z': 'e.jpg'}}
        prioritize_photos(product, detail, ['a.jpg', 'b.jpg', 'e.jpg'], traits.get)
        # b is the same shot as c at a lower size; e is too small next to c.
        self.assertEqual(detail['photos'], ['c.png', 'd.jpg', 'a.jpg'])
        self.assertEqual(product['img'], 'c.png')
        self.assertEqual(detail['variantPhotos'], {'x': 'a.jpg', 'y': 'c.png', 'z': 'c.png'})
        untouched = {'photos': ['a.jpg', 'b.jpg']}
        prioritize_photos({'img': 'a.jpg'}, untouched, ['a.jpg'], None)
        self.assertEqual(untouched['photos'], ['a.jpg', 'b.jpg'])

    def test_bronnitsy_thicknesses_share_one_card(self):
        articles = ['11030500145', '11035500145', '11035500150']
        for card, offer, article in zip(self.plan['products'], self.plan['offers'], articles):
            card.update(n='Цепь из красного золота, плетение Нонна', c='Цепи', art=article)
            card['modelIdentity'].update(article=article, kind='цепь', Производитель='ооо "бронницкий ювелирный завод"',
                                         **{'property:Вид плетения': 'нонна', 'property:Диаметр': '0,' + article[3:5]})
            offer.update(article=article, size=article[-2:])
        hashes = {key: key for key in self.hashes}
        out = self.auto(hashes=hashes)[0]
        self.assertEqual(len(out['products']), 1)
        # Another weave or factory, or an extra property, keeps the series apart.
        for key, value in [('property:Вид плетения', 'нонна легковес'), ('Производитель', 'другая фабрика'), ('Ширина', '4 мм')]:
            changed = deepcopy(self.plan)
            changed['products'][0]['modelIdentity'][key] = value
            self.assertEqual(len(self.auto(changed, hashes=hashes)[0]['products']), 2, key)

    def test_owner_weave_decisions(self):
        def chains(weaves, names, specs=None):
            plan = deepcopy(self.plan)
            for i, card in enumerate(plan['products']):
                card.update(n=names[i], c='Цепи')
                card['modelIdentity'].update(kind='цепь')
                card['modelIdentity'].pop('property:Вид плетения', None)
                if weaves[i]:
                    card['modelIdentity']['property:Вид плетения'] = weaves[i]
                plan['details'][card['id']]['specs'] = [['Вид плетения', (specs or weaves)[i]]] if (specs or weaves)[i] else []
            return self.auto(plan, hashes={k: k for k in self.hashes})[0]
        name = 'Цепь из серебра, плетение двойной ромб'
        # А: word order does not matter; «двойной» is shown first.
        out = chains(['двойной ромб', 'ромб двойной', 'ромб двойной'], [name] * 3, ['Двойной ромб', 'Ромб двойной', 'Ромб двойной'])
        self.assertEqual(len(out['products']), 1)
        self.assertEqual(dict(out['details'][out['products'][0]['id']]['specs'])['Вид плетения'], 'Двойной ромб')
        # Б: a blank weave follows the name.
        self.assertEqual(len(chains(['', 'двойной ромб', ''], [name] * 3)['products']), 1)
        # Г: a property contradicting the name follows the name.
        self.assertEqual(len(chains(['бисмарк', 'двойной ромб', 'панцирная'], [name] * 3)['products']), 1)
        # В: «легковес» is another product with its own name.
        nonna = 'Цепь из серебра, плетение Нонна'
        out = chains(['нонна', 'нонна легковес', 'нонна'], [nonna] * 3, ['Нонна', 'Нонна легковес', 'Нонна'])
        self.assertEqual(sorted(p['n'] for p in out['products']),
                         ['Цепь из серебра, плетение Нонна', 'Цепь из серебра, плетение Нонна легковес'])
        # А: «двойной» goes first in the name too.
        out = chains(['двойная панцирная'] * 3, ['Цепь из золота, плетение панцирная двойная'] * 3)
        self.assertEqual(out['products'][0]['n'], 'Цепь из золота, плетение двойное панцирное')
        # Б: a name without a weave gets the weave of the property.
        out = chains(['', '', 'сингапур'], ['Цепь из серебра'] * 3, ['', '', 'Сингапур'])
        self.assertIn('Цепь из серебра, плетение сингапур', [p['n'] for p in out['products']])

    def test_offer_diameter_from_article_or_property(self):
        from integration.publish_catalog import offer_diameter
        bron = {'Производитель': {'ООО "Бронницкий ювелирный завод"'}, 'Диаметр': {'0,30'}}
        self.assertEqual(offer_diameter('11035500145', 'Цепи', bron), '0,35')
        self.assertEqual(offer_diameter('12120382120', 'Браслеты', bron), '1,20')
        other = {'Производитель': {'Другая фабрика'}}
        self.assertEqual(offer_diameter('Ц-1', 'Цепи', dict(other, Диаметр={'055'})), '0,55')
        self.assertEqual(offer_diameter('Ц-1', 'Цепи', dict(other, Диаметр={'0.4'})), '0,40')
        self.assertEqual(offer_diameter('Ц-1', 'Цепи', dict(other, **{'Диаметр проволоки': {'1,00'}})), '1,00')
        self.assertEqual(offer_diameter('Ц-1', 'Серьги', dict(other, Диаметр={'0,40'})), '')
        self.assertEqual(offer_diameter('Ц-1', 'Цепи', other), '')
        from integration.publish_catalog import offer_assay
        self.assertEqual([offer_assay(v) for v in ('Золото 750 пробы', 'Серебро 925 пробы', 'Ag 925 Au 585', '')],
                         ['750', '925', '', ''])

    def test_photo_measurement_white_and_same_shot(self):
        import tempfile
        from pathlib import Path
        from PIL import Image, ImageDraw
        from integration.catalog_media import measure_photo
        def shot(path, size, margin, shape='ring', background=(255, 255, 255, 255)):
            img = Image.new('RGBA', (size, size), background)
            draw = ImageDraw.Draw(img)
            box = (margin, margin * 1.4, size - margin, size - margin)
            if shape == 'ring':
                draw.ellipse(box, outline=(160, 120, 40, 255), width=max(2, size // 25))
                draw.rectangle((size * .45, margin * 1.4, size * .55, size * .5), fill=(90, 90, 90, 255))
            else:
                draw.polygon([(size / 2, margin), (size - margin, size - margin), (margin, size * .6)], fill=(90, 90, 90, 255))
            (img if str(path).endswith('.png') else img.convert('RGB')).save(path)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            shot(folder / 'big.png', 1000, 150, background=(0, 0, 0, 0))
            # The same shot saved again at 225 px on white, with a wider margin.
            copy = Image.new('RGBA', (1300, 1300), (255, 255, 255, 255))
            copy.alpha_composite(Image.open(folder / 'big.png').convert('RGBA'), (150, 150))
            copy.convert('RGB').resize((225, 225)).save(folder / 'small.jpg', quality=70)
            shot(folder / 'other.jpg', 1000, 150, 'other')
            shot(folder / 'grey.jpg', 600, 90, background=(180, 180, 180, 255))
            big, small, other, grey = (measure_photo(folder / n) for n in ('big.png', 'small.jpg', 'other.jpg', 'grey.jpg'))
        distance = lambda a, b: bin(int(a['shape'], 16) ^ int(b['shape'], 16)).count('1')
        self.assertEqual((big['white'], small['white'], grey['white']), (1.0, 1.0, 0.0))
        self.assertLessEqual(distance(big, small), 5)
        self.assertGreater(distance(big, other), 5)
        self.assertEqual(big['pixels'], 10**6)

    def test_peer_spelling_uses_catalog_consensus(self):
        from collections import Counter
        title=canonical_title(['Кольцо необычное','Кольцо неообычное'],Counter({'кольцо':20,'необычное':8,'неообычное':1}))
        self.assertEqual(title,'Кольцо необычное')

    def test_typos_and_labels(self):
        self.assertEqual(clean_title('Кольцо из комбинрованного золота Collection sale'), 'Кольцо из комбинированного золота')
        self.assertEqual(title_match('Кольцо помолвочное','Помолвочное кольцо'),'normalized')
        self.assertEqual(title_match('Кольцо необычное','Кольцо неообычное'),'typo')
        self.assertEqual(title_match('Кольцо с алмазом','Кольцо с синтетическим алмазом'),'different')

if __name__=='__main__':unittest.main()
