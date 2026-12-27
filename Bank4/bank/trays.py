import os,time, jwt, requests, yaml, json, joblib
from psycopg.types.json import Jsonb
from .common import ROOT, OUT, CUT, connect, save, config, digest
from .model import FEATURES, FV, VERSION, matrix
TRAYS = {
 'CustomersTray':('customers_tray',['branch_id','account_status'],[]),
 'UsageTray':('usage_tray',[],FEATURES[:2]+FEATURES[4:5]),
 'BillingTray':('billing_tray',[],FEATURES[2:4]+['bill_count']),
 'CustomerProductsTray':('assignments_tray',['active_plans'],['products']),
 'ServiceTray':('service_tray',[],FEATURES[5:]),
 'RiskTray':('risk_tray',['model_version','assessment_id'],['risk_score','threshold'])}
KEYS=['customer_id','as_of','version','loaded_at']
def build():
    cubes=[]
    for name,(view,fields,metrics) in TRAYS.items():
        dims=[dict(name=k,sql=k,type='string') for k in KEYS+fields]
        measures=[dict(name=k,sql=k,type='max' if k in ('risk_score','threshold','days_since_last_action') else 'sum') for k in metrics]
        cubes.append(dict(name=name,sql=f"SELECT *, 1 AS row_unit FROM {view}",dimensions=dims,
                          measures=measures+[dict(name='source_rows',sql='row_unit',type='sum')],refresh_key={'every':'10 second'}))
    (ROOT/'cube/model/trays.yml').write_text(yaml.safe_dump({'cubes':cubes},sort_keys=False))
    with connect() as db:
        db.execute((ROOT/'sql/trays.sql').read_text())
def query(name):
    _,fields,metrics=TRAYS[name]
    q={'dimensions':[name+'.'+k for k in KEYS+fields],'measures':[name+'.'+k for k in metrics+['source_rows']]}
    token=jwt.encode({'role':'model','exp':int(time.time())+120},config()['CUBE_SECRET'],algorithm='HS256')
    for _ in range(15):
        response=requests.post('http://127.0.0.1:'+os.getenv('TRAY_PORT','54004')+'/cubejs-api/v1/load',headers={'Authorization':token},
                               json={'query':q,'renewQuery':True},timeout=50)
        body=response.json()
        if body.get('error')!='Continue wait': break
        time.sleep(1)
    if 'data' not in body: raise ValueError(str(body.get('error'))[:650])
    data=[{k.split('.')[1]:v for k,v in row.items()} for row in body['data']]
    save(('operational/' if os.getenv('TRAY_PORT') else '')+name+'.json',{'query':q,'data':data})
    if len(data)!=10 or len({r['customer_id'] for r in data})!=10 or any(int(r['source_rows'])!=1 for r in data):
        raise ValueError(f'Incomplete or duplicated {name}')
    return {r['customer_id']:r for r in data}
def score():
    trays={n:query(n) for n in TRAYS if n!='RiskTray'}
    spec=json.loads((OUT/'frozen.json').read_text())
    assert digest(OUT/'model.joblib')==json.loads((OUT/'test.json').read_text())['model_sha256']
    model=joblib.load(OUT/'model.joblib')
    results=[]
    with connect() as db:
        batch=db.execute('select version,as_of,loaded_at from batch').fetchone()
        # Cube serializes UTC timestamps at millisecond precision.
        for k in ('as_of','loaded_at'):
            batch[k]=batch[k].replace(tzinfo=None).isoformat(timespec='milliseconds')
        for cid in sorted(trays['CustomersTray']):
            group=[d[cid] for d in trays.values()]
            if any(any(r[k]!=v for k,v in batch.items()) for r in group):
                raise ValueError('Mismatched source watermark')
            merged={k:v for r in group for k,v in r.items()}
            if float(merged['bill_count'])!=6 or float(merged['products'])!=3: raise ValueError('Incomplete data')
            f={k:float(merged[k]) if merged[k]!=None else None for k in FEATURES}
            if any(f[k]==None for k in FEATURES[:4]): raise ValueError('Unknown closed bill or missing usage')
            risk=float(model.predict_proba(matrix([f]))[0,1])
            aid='risk-'+cid+'-'+VERSION+'-20261201'
            provenance={'trays':list(trays),'plans':merged['active_plans'],**batch}
            db.execute('insert into feature_snapshots values(%s,%s,%s,%s,%s) on conflict do nothing',
                       (cid,CUT,FV,Jsonb(f),Jsonb(provenance)))
            db.execute('''insert into risk_scores(assessment_id,customer_id,as_of,model_version,feature_version,threshold,risk_score,evidence)
                          values(%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing''',
                       (aid,cid,CUT,VERSION,FV,spec['threshold'],risk,Jsonb(provenance)))
            existing=db.execute('select * from risk_scores join feature_snapshots using(customer_id,as_of,feature_version) where assessment_id=%s',(aid,)).fetchone()
            if existing['features']!=f or abs(existing['risk_score']-risk)>1e-10: raise ValueError('Historical snapshot changed')
            results.append(dict(customer_id=cid,features=f,score=risk,flagged=risk>=spec['threshold'],threshold=spec['threshold'],evidence=provenance))
        for k in FEATURES[:4]:
            measured=sum(r['features'][k] for r in results)
            original=db.execute(f"select sum({k}) n from {'usage_tray' if k.startswith('actions') else 'billing_tray'}").fetchone()['n']
            assert measured==original
    save('predictions.json',results)
    print([(r['customer_id'],round(r['score'],3),r['flagged']) for r in results])
    query('RiskTray')
if __name__=='__main__':
    import sys
    if 'build' in sys.argv: build()
    else: score()
