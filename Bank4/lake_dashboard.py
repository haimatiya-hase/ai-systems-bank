"""Launch with Bank3 .venv from the Bank3 directory."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path.cwd()))
from charts import Board
root=Path(__file__).resolve().parent
env=dict(l.split('=',1) for l in (root/'.env').read_text().splitlines() if '=' in l)
b=Board()
b.create('Operations','updated_at',{'Offers and cases':['offers','cases_opened'],'Changes and billing':['scheduled','applied','bills']},'postgresql+psycopg2://dashboard:'+env['DASH_KEY']+'@analytics:15432/cube?sslmode=disable')
data=b.read('Operations')
print(data)
out=root/'output/operational'
counts={r['kind']:r['n'] for r in json.loads((out/'lake.json').read_text())['counts']}
metrics={k:v for rows in data.values() for r in rows for k,v in r.items()}
for k,kind in zip(['offers','cases_opened','scheduled','applied','bills'],['OFFER_CREATED','RETENTION_CASE_CREATED','CHANGE_SCHEDULED','CHANGE_APPLIED','BILL_CALCULATED']):
 assert metrics[k]==counts.get(kind,0)
(out/'dashboard.json').write_text(json.dumps(data,indent=2))
