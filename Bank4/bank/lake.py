"""Publish the authenticated app's outbox and the six as-of trays as a certified batch."""
from .common import connect,save,PRIVATE,ROOT,OUT
from .trays import TRAYS,KEYS
from datetime import datetime,timezone
from decimal import Decimal
import json,subprocess,os
from pathlib import Path
def encode(x):
 if isinstance(x,datetime):return x.astimezone(timezone.utc).replace(tzinfo=None).isoformat(timespec='milliseconds')
 return str(x)
def prepare():
 with connect() as db:
  db.execute('set transaction isolation level repeatable read, read only')
  data=db.execute('select event_id,kind,payload,created_at from outbox order by event_id').fetchall()
  for name,(view,fields,metrics) in TRAYS.items():
   for r in db.execute('select '+','.join(KEYS+fields+metrics)+' from '+view+' order by customer_id'):
    data.append(dict(event_id=name+'-'+r['customer_id'],kind=name,payload=r))
  counts=db.execute('select kind,count(*) n from outbox group by 1').fetchall()
  print(counts)
 f=PRIVATE/'lake.json';f.write_text(json.dumps(data,default=encode))
 b3=Path(os.getenv('BANK3_DIR',ROOT.parents[1]/'מטלות מספר 3'/'Bank3')).resolve()
 run=subprocess.run(['.venv/bin/python','snapshot.py',str(f),'b4'],cwd=b3,check=True,capture_output=True,text=True)
 receipt=json.loads(run.stdout.strip().splitlines()[-1])
 save('operational/lake.json',dict(**receipt,counts=counts,at=datetime.now(timezone.utc)))
 model(receipt['table'])
def model(table):
 out=[]
 def add(name,query,dims,measures,group):
  base='Source'+name
  obj=dict(sql=query,public=False,dimensions={k:dict(sql=k,type='string') for k in dims},measures={k:dict(sql=k,type='max') for k in measures})
  out.append("cube('"+base+"',"+json.dumps(obj)+");")
  out.append("view('"+name+"',{public:true,access_policy:[{group:'"+group+"',member_level:{includes:'*'},row_level:{allow_all:true}}],cubes:[{join_path:"+base+",includes:"+json.dumps(dims+measures)+"}]});")
 kind="get_json_string(payload,'$.kind')"
 for name,(_,fields,metrics) in TRAYS.items():
  cols=[f"get_json_string(payload,'$.payload.{k}') AS `{k}`" for k in KEYS+fields]
  cols.extend(f"cast(get_json_string(payload,'$.payload.{k}') as decimal(24,14)) AS `{k}`" for k in metrics)
  add(name,"select "+','.join(cols)+",1 as row_unit from lake.bank."+table+" where "+kind+"='"+name+"'",KEYS+fields,metrics+['row_unit'],'model')
 events={'offers':'OFFER_CREATED','scheduled':'CHANGE_SCHEDULED','applied':'CHANGE_APPLIED','bills':'BILL_CALCULATED','cases_opened':'RETENTION_CASE_CREATED'}
 cols=[f"sum(case when {kind}='{v}' then 1 else 0 end) as {k}" for k,v in events.items()]
 add('Operations',"select max(get_json_string(payload,'$.created_at')) as updated_at,"+','.join(cols)+' from lake.bank.'+table,['updated_at'],list(events),'dashboard')
 (PRIVATE/'models').mkdir(exist_ok=True)
 (PRIVATE/'models'/'bank4.js').write_text('\n'.join(out).replace('row_unit','source_rows'))
if __name__=='__main__':prepare()
