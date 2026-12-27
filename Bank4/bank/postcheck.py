"""Verify the persisted effects of the two demo decisions without advancing the clock."""
from .billing import calculate_bill,verify
from .graph import query_customer_graph
from .common import connect,save
from datetime import datetime,timezone
def verify_demo():
 with connect() as db:
  before=verify(db)
  assert before['verified']==90
  evidence={'historical_ils':before['total_ils'],'periods':[]}
  for c,p,month,plan in [('C001','P01','2026-12','PAYG'),('C001','P01','2027-01','TRANSFER8'),('C003','P02','2027-01','PAYG')]:
   bill=calculate_bill(db,c,p,month)
   graph=query_customer_graph(db,'R001',c,'profile',datetime.fromisoformat(month+'-01T00:00:00+00:00'))
   assert bill['plan_id']==plan and any(plan in str(row) and p in str(row) for row in graph['rows'])
   evidence['periods'].append(dict(customer=c,product=p,period=month,bill=bill,graph=graph))
  case=db.execute("select * from retention_cases where customer_id='C003'").fetchall()
  assert len(case)==1 and case[0]['decline_reason'] is None and case[0]['follow_up_permission']=='UNKNOWN'
  assert db.execute("select count(*) n from plan_change_orders where customer_id='C001'").fetchone()['n']==1
  save('operational/period_check.json',evidence)
  print([(r['period'],r['bill']['plan_id'],r['bill']['total_charge_ils']) for r in evidence['periods']])
if __name__=='__main__':verify_demo()
