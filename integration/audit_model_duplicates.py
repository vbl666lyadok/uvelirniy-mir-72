"""Read-only audit of remaining model splits. Does not publish or merge products."""
import hashlib,json,re,sys
from collections import defaultdict,Counter
from itertools import combinations
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from integration.model_groups import norm

def run():
    plan=json.loads((ROOT/'.local/1c-catalog-plan.json').read_text())
    source=(ROOT/'preview/data.js').read_text();decoder=json.JSONDecoder()
    def published(name):return decoder.raw_decode(source.split('window.'+name+' = ',1)[1])[0]
    products=published('UM_PRODUCTS');offers=published('UM_1C_OFFERS');details=published('UM_PRODUCT_DETAILS')
    byid={p['id']:p for p in plan['products']}
    assert set(byid)=={p['id'] for p in products},'Rebuild plan before audit: IDs differ'
    for p in products:p['identity']=byid[p['id']]['modelIdentity']
    variants=defaultdict(list)
    for o in offers:variants[o['modelId']].append(o)
    paths=sorted({src for p in products for src in details[p['id']]['photos']})
    def sha(src):
        path=ROOT/'preview'/src
        return src,hashlib.sha256(path.read_bytes()).hexdigest()
    with ThreadPoolExecutor(max_workers=4) as pool:hashes=dict(pool.map(sha,paths))
    photo_index=defaultdict(set);main_index=defaultdict(set);article_index=defaultdict(list);by_identity=defaultdict(list)
    for p in products:
        p['photoHashes']=set(hashes[src] for src in details[p['id']]['photos']);p['mainHash']=hashes[p['img']]
        main_index[p['mainHash']].add(p['id'])
        article_index[norm(p['art'])].append(p)
        by_identity[json.dumps(p['identity'],sort_keys=True)].append(p)
        for h in p['photoHashes']:photo_index[h].add(p['id'])
    byid={p['id']:p for p in products}
    pair_sources=defaultdict(set)
    for group in article_index.values():
        if not group[0]['art']:continue
        for a,b in combinations(group,2):pair_sources[tuple(sorted([a['id'],b['id']]))].add('same_article')
    # Shared packaging and certificates are not evidence of the same jewelry.
    for digest,main_owners in main_index.items():
        for a in main_owners:
            for b in photo_index[digest]:
                if a!=b:pair_sources[tuple(sorted([a,b]))].add('identical_photo')
    pairs=[]
    for (aid,bid),reasons in pair_sources.items():
        a,b=byid[aid],byid[bid]
        diff={key:[a['identity'][key],b['identity'][key]] for key in a['identity'] if a['identity'][key]!=b['identity'][key]}
        same_photo=a['mainHash'] in b['photoHashes'] or b['mainHash'] in a['photoHashes'];same_main=a['mainHash']==b['mainHash']
        category='strong' if not diff and same_photo else 'photo_review' if not diff else 'attribute_review' if 'same_article' in reasons else 'cross_article_photo'
        pairs.append(dict(a=aid,b=bid,status=category,sameMain=same_main,samePhoto=same_photo,differences=diff,nameDiff=norm(a['n'])!=norm(b['n']),inStock=any(a['st']) and any(b['st']),reasons=sorted(reasons)))
    # Non-overlapping groups for high-confidence splits; other comparisons remain pairs.
    parent={p['id']:p['id'] for p in products}
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for pair in pairs:
        if pair['status']=='strong':parent[find(pair['a'])]=find(pair['b'])
    buckets=defaultdict(list)
    for p in products:buckets[find(p['id'])].append(p['id'])
    groups=[g for g in buckets.values() if len(g)>1]
    groups.sort(key=lambda g:(-sum(any(byid[x]['st']) for x in g),-len(g),norm(byid[g[0]]['art'])))
    def card(p):
        vv=variants[p['id']];available=[v for v in vv if any(v['stock'])]
        return dict(id=p['id'],name=p['n'],article=p['art'],category=p['c'],image=p['img'],price=p['p'],stock=sum(p['st']),sizes=sorted({v['size'] or 'без размера' for v in vv}),availableSizes=sorted({v['size'] or 'без размера' for v in available}),sourceIds=[v['id'] for v in vv],identity=p['identity'],url='http://127.0.0.1:8767/product.html?id='+p['id'])
    report=dict(checkedAt='2026-11-16',snapshot=plan['meta']['date'],summary=dict(cards=len(products),offers=len(offers),photos=len(paths),candidatePairs=len(pairs),pairCategories=dict(Counter(x['status'] for x in pairs)),strongGroups=len(groups),strongCards=sum(map(len,groups)),extraCards=sum(len(g)-1 for g in groups),strongGroupsWithAtLeastTwoInStock=sum(sum(any(byid[x]['st']) for x in g)>=2 for g in groups)),groups=[dict(article=byid[g[0]]['art'],ids=g,inStockCards=sum(any(byid[x]['st']) for x in g),nameDiff=len({norm(byid[x]['n']) for x in g})>1) for g in groups],pairs=pairs,cards={p['id']:card(p) for p in products})
    destination=ROOT/'.local/catalog-duplicate-audit-20261116.json';destination.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report['summary'],ensure_ascii=False,indent=2))
    for g in report['groups'][:15]:print(g['article'],len(g['ids']),g['inStockCards'],[byid[x]['n'] for x in g['ids']][:3])
    print('SCREENSHOT',json.dumps([x for x in pairs if byid[x['a']]['art']=='94014482' and byid[x['b']]['art']=='94014482'],ensure_ascii=False))
if __name__=='__main__':run()
