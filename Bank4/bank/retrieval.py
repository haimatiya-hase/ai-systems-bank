"""Character TF-IDF embeddings, cosine search and deterministic term checks."""
import re, json
from decimal import Decimal
from datetime import date
from sklearn.feature_extraction.text import TfidfVectorizer
from .common import DATA, digest, save, rows

BASE=DATA/'rag_products'
JAN=date(2027,1,1)

def chunks():
    manifest=json.loads((BASE/'manifest.json').read_text())
    for doc in manifest['documents']:
        path=BASE/doc['path']
        if digest(path)!=doc['sha256']: raise ValueError('Document integrity failure')
        if not doc['include_in_current_index'] or doc['status']!='current': continue
        text=path.read_text()
        parts=list(re.finditer(r'^## (.+)$',text,re.M))
        for i,m in enumerate(parts):
            stop=parts[i+1].start() if i+1<len(parts) else len(text)
            yield dict(doc,chunk_id=doc['document_id']+'#'+str(i+1),title=m[1],
                       line=text[:m.start()].count('\n')+1,text=text[m.start():stop].strip())

def check_prices(chunk,prices):
    for line in chunk['text'].splitlines():
        if not line.startswith('| '): continue
        plan=line.split('|')[1].strip()
        if plan=='plan_id': continue
        p=prices.get(plan)
        if not p or (p['catalog_version'],p['terms_version'])!=(chunk['catalog_version'],chunk['terms_version']): return False
        values=list(map(Decimal,re.findall(r'\d+(?:\.\d+)?',line.split('|',2)[2])))
        expected=[p['rate']] if plan=='PAYG' else [p['monthly_fee_ils'],p['included_quantity'],p['rate']]
        if values!=expected: return False
    return {line.split('|')[1].strip() for line in chunk['text'].splitlines() if line.startswith('| ') and 'plan_id' not in line}==set(prices)

def retrieve_product_terms(question,day=JAN,product=None,prices=None,policy=False):
    docs=[r for r in chunks() if r['valid_from']<=day.isoformat()<=r['valid_to']
          and (not product or r['product_id']==product) and (not policy or r['document_type']=='POLICY')]
    if not docs: return {'status':'no_valid_document','top3':[]}
    v=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),sublinear_tf=True)
    x=v.fit_transform([r['title']+' '+r['text'] for r in docs])
    sims=(x@v.transform([question]).T).toarray().ravel()
    top=[dict(docs[i],similarity=round(float(sims[i]),5)) for i in (-sims).argsort()[:3]]
    status='supported' if top[0]['similarity']>=0.09 else 'abstain'
    if prices is not None:
        tariff=next((r for r in docs if r['title']=='מחירים ומכסות'),None)
        if not tariff or not check_prices(tariff,prices): status='conflict'
    return dict(status=status,top3=top)

def evaluate():
    tests=[
      ('כמה עולה TRANSFER8 לחודש?', 'P01',1),
      ('TRANSFER20 כמה העברות כלולות וכמה עולה כל העברה נוספת?', 'P01',1),
      ('DOC10 מחיר חריגה אישור נוסף', 'P02',1),
      ('ASSIST4 טיפול נוסף מחיר', 'P03',1),
      ('ביטול חבילה בתום חודש החיוב ללא קנס ביטול', 'P02',2),
      ('מה תוקף ומקור המסמך?', 'P03',3),
      ('האם TRANSFER8 בארכיון תקף ביולי 2026?', 'P01',None),
      ('מה צבע המכונית של המנכ״ל?',None,None),
      ('שירות שיווק ורשות לפנות כשיש פניית שירות פתוחה',None,2),
      ('שתי החלטות נפרדות ואישור הנציג',None,3),
      ('הלקוח דחה את ההצעה. האם לתאם שיחת המשך?',None,5),
      ('TRANSFER8 מחיר 40 שקלים בניגוד למסמך המחיר', 'P01',1)]
    evidence=[]
    for i,(q,product,idx) in enumerate(tests,1):
        prices=None
        if i==12:
            prices={r['plan_id']:dict(r,rate=Decimal(8),monthly_fee_ils=Decimal(r['monthly_fee_ils']),included_quantity=int(r['included_quantity'])) for r in rows('pricing_plans') if r['covered_product_id'] in ('','P01')}
            prices['TRANSFER8']['monthly_fee_ils']=Decimal(40)
        result=retrieve_product_terms(q,date(2026,7,1) if i==7 else JAN,product,prices)
        expected=(f'CAT-{product}-2026.09.1' if product else 'POLICY-RETENTION-2026.12.1')+f'#{idx}' if idx else None
        hits=[r['chunk_id'] for r in result['top3']]
        status={7:'no_valid_document',8:'abstain',12:'conflict'}.get(i,'supported')
        evidence.append(dict(id=i,question=q,product=product,expected=expected,expected_status=status,top3=hits,
                             status=result['status'],passed=(expected is None or expected in hits) and status==result['status']))
    save('chunks.json',list(chunks()))
    save('retrieval.json',evidence)
    return evidence
if __name__=='__main__':
    print([r for r in evaluate() if not r['passed']])
