"""Export operational evidence separately from synthetic fixture captures."""
from .common import OUT,connect,save
from .fixture import export
def export_operational():
    with connect() as db:
        if db.info.dbname!='bank4': raise RuntimeError('Only the operational database may be exported here')
        db.execute('set transaction isolation level repeatable read, read only')
        dest=OUT/'operational'
        export(db,dest)
        save('operational/offers.json',db.execute('select * from offers order by created_at,offer_id').fetchall())
        save('operational/decisions.json',db.execute('select * from human_decisions order by decided_at,decision_id').fetchall())
        save('operational/orders.json',db.execute('select * from plan_change_orders order by requested_at').fetchall())
        save('operational/events.json',db.execute("select event_id,kind,created_at,published_at from outbox order by created_at,event_id").fetchall())
        print(db.execute("select count(*) decisions from human_decisions").fetchone())


def refresh_evidence():
    import os
    from .stream import publish,check
    if os.getenv('BANK4_FIXTURE')=='1': return
    broker=os.getenv('BANK4_BROKER','127.0.0.1:39094')
    topic=os.getenv('BANK4_TOPIC','bank4.events.v1')
    try:
        with connect() as db:
            db.execute('select pg_advisory_xact_lock(44004)')
            publish(db,broker,topic)
        with connect() as db:
            save('operational/kafka.json',check(db,broker,topic))
    finally:
        export_operational()

if __name__=='__main__': refresh_evidence()
