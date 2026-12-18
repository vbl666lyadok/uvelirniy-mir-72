import unittest
from copy import deepcopy
from integration.model_groups import identity, create_registry, apply_registry

class GroupingTests(unittest.TestCase):
    def setUp(self):
        self.signature=identity('R-1',{'Цвет металла':'Белое золото','Проба металла':'585','Вставка':'Фианит','Производитель':'Фабрика','Вставка (Полный)':'1 фианит'},'Кольцо')
        self.plan=dict(products=[],details={},offers=[],meta={},images=[])
        for i,size in enumerate(['16','17','17']):
            sid='source-'+str(i);mid='1c-'+sid;photo='assets/1c/'+sid+'.jpg'
            self.plan['products'].append(dict(id=mid,sourceId=sid,modelIdentity=deepcopy(self.signature),n='Кольцо',c='Кольца',art='R-1',p=100+i,img=photo,st=[i,0,0,0]))
            self.plan['offers'].append(dict(id=sid,modelId=mid,size=size,price=100+i,weight=str(i+1),stock=[i,0,0,0],article='R-1'))
            self.plan['details'][mid]=dict(photos=[photo],photoOriginals=[photo],specs=[])
        self.hashes={p['sourceId']+'.jpg':'same-product-photo' for p in self.plan['products']}
        self.registry=create_registry(self.plan,self.hashes)
    def test_only_strict_multi_size_matches(self):
        self.assertEqual(len(self.registry['groups']),1)
        for attribute in ['Цвет металла','Проба металла','Вставка','Производитель','Посадка','Вставка (Полный)']:
            p=deepcopy(self.plan);p['products'][0]['modelIdentity'][attribute]='different'
            self.assertEqual(len(create_registry(p,self.hashes)['groups']),0)
        p=deepcopy(self.plan);p['products'][0]['n']='Другое исполнение'
        self.assertEqual(len(create_registry(p,self.hashes)['groups']),0)
        different=deepcopy(self.hashes);different['source-0.jpg']='other-photo'
        self.assertEqual(len(create_registry(self.plan,different)['groups']),0)
    def test_no_merge_with_missing_key_or_only_one_size(self):
        for p in self.plan['products']:p['modelIdentity']['Производитель']=''
        self.assertEqual(create_registry(self.plan,self.hashes)['groups'],[])
    def test_preserves_every_source_and_stock_without_mutating_input(self):
        original=deepcopy(self.plan);result=apply_registry(self.plan,self.registry,self.hashes)
        self.assertEqual(self.plan,original);self.assertEqual(len(result['products']),1)
        self.assertEqual(result['products'][0]['st'],[3,0,0,0])
        self.assertEqual(result['products'][0]['p'],101) # zero-stock 100 excluded
        self.assertEqual(len(result['details'][result['products'][0]['id']]['photos']),1)
        self.assertEqual(len(result['offers']),3)
        for before,after in zip(original['offers'],result['offers']):
            self.assertEqual({k:v for k,v in before.items() if k!='modelId'},{k:v for k,v in after.items() if k!='modelId'})
    def test_identity_survives_name_photo_price_and_stock_changes(self):
        first=apply_registry(self.plan,self.registry)
        for p in self.plan['products']:p['n']='Новое название';p['img']='assets/1c/new.jpg'
        self.plan['offers'][0]['price']=1000;self.plan['offers'][0]['stock']=[5,0,0,0]
        second=apply_registry(self.plan,self.registry)
        self.assertEqual(first['products'][0]['id'],second['products'][0]['id'])
        self.assertEqual(second['products'][0]['st'],[8,0,0,0])
        self.assertEqual(second,apply_registry(self.plan,self.registry))
    def test_removed_member_does_not_lose_parent_and_new_member_not_auto_merged(self):
        self.plan['products']=self.plan['products'][1:];self.plan['offers']=self.plan['offers'][1:]
        p=deepcopy(self.plan['products'][0]);p.update(id='1c-new',sourceId='new')
        self.plan['products'].append(p);self.plan['details'][p['id']]=dict(photos=[p['img']])
        offer=deepcopy(self.plan['offers'][0]);offer.update(id='new',modelId='1c-new');self.plan['offers'].append(offer)
        result=apply_registry(self.plan,self.registry)
        self.assertEqual(len(result['products']),2)
        self.assertIn('1c-source-0',result['aliases'])
        self.assertEqual(result['offers'][-1]['modelId'],'1c-new')
    def test_conflicting_critical_fields_or_duplicate_members_fail(self):
        self.plan['products'][0]['modelIdentity']['Цвет металла']='Красное золото'
        with self.assertRaisesRegex(ValueError,'characteristics changed'):apply_registry(self.plan,self.registry)
        r=deepcopy(self.registry);r['groups'][0]['sourceIds'].append('source-0')
        with self.assertRaisesRegex(ValueError,'multiple models'):apply_registry(self.plan,r)

if __name__=='__main__':unittest.main()
