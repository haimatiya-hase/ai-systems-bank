"""Isolated synthetic acceptance tests. Never record these as human approvals."""
import os, csv, time, requests
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from psycopg import sql
from psycopg.types.json import Jsonb
from .workflow import *
from .common import connect,OUT,PRIVATE,save
LABEL='פלט מדומה לבדיקת תהליך'
def setup():
    os.umask(0o077)
    (PRIVATE/'fixture.properties').write_text((PRIVATE/'db.properties').read_text().replace('5432/bank4','5432/bank4_fixture'))
    assert not os.getenv('BANK4_FIXTURE')
    with connect() as db:
        db.autocommit=True
        if db.execute("select 1 from pg_database where datname='bank4_fixture'").fetchone():
            raise RuntimeError('Fixture database already exists. Preserve existing evidence.')
        db.execute('create database bank4_fixture')
    os.environ['BANK4_FIXTURE']='1'
    from .initialise import initialise
    with connect() as dst:
        assert dst.info.dbname=='bank4_fixture'
        initialise(dst)
        os.environ.pop('BANK4_FIXTURE')
        with connect() as src:
            for table in ('feature_snapshots','risk_scores'):
                for row in src.execute(f'select * from {table}').fetchall():
                    dst.execute(f"insert into {table} values("+','.join(['%s']*len(row))+")",
                                [Jsonb(v) if isinstance(v,dict) else v for v in row.values()])
        # Explicit test double in a distinct DB, with separate identity and model version.
        dst.execute("""update risk_scores set model_version='MOCK-HIGH',risk_score=0.91,
          assessment_id='MOCK-'||customer_id, evidence=jsonb_build_object('fixture',%s::text)
          where customer_id in ('C001','C003')""",(LABEL,))
def export(db,dest):
    dest.mkdir(parents=True,exist_ok=True)
    for table,file in [('customer_products','customer_products_updated'),('retention_cases','retention_cases')]:
        with (dest/(file+'.csv')).open('wb') as out:
            with db.cursor().copy(f'COPY (SELECT * FROM {table} order by 1) TO STDOUT CSV HEADER') as stream:
                for block in stream:out.write(block)
def test():
    os.environ['BANK4_FIXTURE']='1'
    jan=next_month(NOW)
    with connect() as db:
        assert db.info.dbname=='bank4_fixture'
        assert not db.execute('select 1 from offers').fetchone()
        assert predict_churn(db,'C001')['model_version']=='MOCK-HIGH'
        a=create_offer(db,'R001','C001','P01')
        b=create_offer(db,'R001','C003','P02')
        for oid in (a,b): record_human_decision(db,'R001',oid,'REP_APPROVED')
    # Commit, reconnect, then replay the same command concurrently.
    def accept(i):
        with connect() as db: return record_human_decision(db,'C001',a,'CUSTOMER_ACCEPTED')
    with ThreadPoolExecutor(2) as pool: states=list(pool.map(accept,range(2)))
    assert states==['CHANGE_SCHEDULED']*2
    with connect() as db:
        for _ in range(2):
            record_human_decision(db,'C003',b,'CUSTOMER_DECLINED',permission='UNKNOWN')
        # Additional January usage lives only in this fixture.
        for i in range(8):
            t=jan+timedelta(days=i)
            db.execute("""insert into purchases(purchase_id,event_id,event_type,purchase_kind,customer_id,product_id,plan_id,
             branch_id,representative_id,purchased_at,billing_period,quantity,unit_price_ils,total_amount_ils,currency,status,source,recorded_at,idempotency_key,operation_id)
             values(%s,%s,'SERVICE_PURCHASE_RECORDED','SERVICE_UNIT','C001','P01','TRANSFER8','B001','R001',%s,'2027-01',1,0,0,'ILS','COMPLETED','TEST_FIXTURE',%s,%s,%s)""",
             (f'FX-{i}',f'FX-EV-{i}',t,t,f'FX-{i}',f'FX-OP-{i}'))
    with connect() as db:
        before=query_customer_graph(db,'R001','C001','profile',NOW)
        after=query_customer_graph(db,'R001','C001','profile',jan)
        route=query_customer_graph(db,'R001','C003','route')
        assert len(route['rows'])==1 and route['rows'][0]['case'].endswith('/RC-'+b)
        for graph,plan in [(before,'PAYG'),(after,'TRANSFER8')]:
            assert {r['plan'].split('/')[-1] for r in graph['rows'] if r['product'].endswith('/P01')}=={plan}
        bills={m:calculate_bill(db,'C001','P01',m) for m in ['2026-11','2026-12','2027-01']}
        assert [v['total_charge_ils'] for v in bills.values()]==[64,0,35]
        assert apply_due(db,jan)==1 and apply_due(db,jan)==0
        events=db.execute("select event_id,kind from outbox where kind not in ('SERVICE_PURCHASE_RECORDED','BILL_CALCULATED') order by created_at").fetchall()
        assert sum(r['kind']=='CHANGE_SCHEDULED' for r in events)==1
        assert sum(r['kind']=='RETENTION_CASE_CREATED' for r in events)==1
        export(db,OUT/'fixture')
        save('fixture/evidence.json',dict(disclosure=LABEL,decisions='AUTOMATED TEST ONLY',states=states,
             before=before,after=after,route=route,bills=bills,events=events))
        print(LABEL,bills,states)
if __name__=='__main__':
    import sys
    if 'setup' in sys.argv:setup()
    else:test()
