"""Regression checks on the recorded role-play and certified snapshot."""
from bank.common import OUT
import json,csv

def read(name):
    return json.loads((OUT/'operational'/name).read_text())

def test_role_audit():
    offers=read('offers.json')
    decisions=read('decisions.json')
    for row in offers:
        refs=[r for r in decisions if (r['offer_id'],r['offer_version'])==(row['offer_id'],row['offer_version'])]
        assert {r['actor_id'] for r in refs}=={'R001',row['customer_id']}
        assert len(refs)==2 and 'REP_APPROVED' in {r['decision'] for r in refs}
        for r in refs:
            assert read('entry_'+r['offer_id']+'_'+r['actor_id']+'.json')['decision']==r['decision']
    assert len(offers)==2
    assert len(read('orders.json'))==1
    with (OUT/'operational/retention_cases.csv').open() as f:
        case,=csv.DictReader(f)
    assert case['customer_id']=='C003' and case['follow_up_permission']=='UNKNOWN'

def test_certified_batch():
    s=read('lake.json')
    assert s['distinct']==read('kafka.json')['distinct']+60
    assert s['last']-s['first']+1==s['distinct']+1
    for tray in ('Usage','Billing','Customers','CustomerProducts','Service','Risk'):
        rows=read(tray+'Tray.json')['data']
        assert len(rows)==len({r['customer_id'] for r in rows})==10
        assert all(int(r['source_rows'])==1 for r in rows)
    d=read('dashboard.json')
    counts={k:v for rs in d.values() for x in rs for k,v in x.items()}
    assert [counts[k] for k in ['offers','scheduled','applied','bills','cases_opened']]==[2,1,0,90,1]
