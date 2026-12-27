from .common import ROOT, DATA, CUT, save, connect, config, digest
from psycopg import sql
import hashlib

TABLES = 'branches service_representatives retention_representatives products pricing_plans customers customer_products purchases billing_history service_cases offers human_decisions plan_change_orders retention_cases'.split()

def initialise(db):
    version = hashlib.sha256(''.join(digest(DATA/(t+'.csv')) for t in TABLES).encode()).hexdigest()
    if not db.execute("select to_regclass('public.batch') id").fetchone()['id']:
        db.execute((ROOT/'sql/schema.sql').read_text())
        for table in TABLES:
            with db.cursor().copy(sql.SQL('COPY {} FROM STDIN CSV HEADER').format(sql.Identifier(table))) as copy:
                copy.write((DATA/(table+'.csv')).read_bytes())
        db.execute('insert into batch(as_of,version) values(%s,%s)',(CUT,version))
        for t,id_col,event in [('purchases','event_id','SERVICE_PURCHASE_RECORDED'),('billing_history','billing_id','BILL_CALCULATED')]:
            db.execute(f"insert into outbox(event_id,kind,payload) select {id_col},'{event}',to_jsonb(x) from {t} x")
    if db.execute('select version from batch where as_of=%s',(CUT,)).fetchone()['version']!=version:
        raise RuntimeError('Inputs changed. Use a separate database for a new snapshot.')
    if not db.execute("select 1 from pg_roles where rolname='graphreader'").fetchone():
        db.execute(sql.SQL('create role graphreader login password {}').format(sql.Literal(config()['READER_SECRET'])))
    db.execute("grant usage on schema public to graphreader")
    db.execute("grant select on all tables in schema public to graphreader")
    counts={t:db.execute(f'select count(*) n from {t}').fetchone()['n'] for t in TABLES}
    per=db.execute("select customer_id,count(*) n from purchases group by 1 order by 1").fetchall()
    if len(per)!=10 or any(r['n']!=50 for r in per) or counts['billing_history']!=90:
        raise ValueError('Unexpected source grain')
    return dict(counts=counts,per_customer=per,version=version,cutoff=CUT)
if __name__=='__main__':
    with connect() as db:
        result=initialise(db)
    save('load.json',result)
    print(result['counts'])
