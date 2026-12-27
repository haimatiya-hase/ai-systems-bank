"""Outbox delivery at least once. Stable IDs are the downstream deduplication keys."""
import json,os,time
from confluent_kafka import Producer,Consumer,TopicPartition
from confluent_kafka.admin import AdminClient,NewTopic
from .common import connect,save

def publish(db,broker='127.0.0.1:39094',topic='bank4.events.v1',replay=False):
    cfg={'bootstrap.servers':broker}
    admin=AdminClient(cfg)
    if topic not in admin.list_topics(timeout=10).topics:
        admin.create_topics([NewTopic(topic,1,1)])[topic].result(timeout=20)
    producer=Producer({**cfg,'enable.idempotence':True,'acks':'all','message.timeout.ms':20000})
    pending=db.execute('select * from outbox where published_at is null or %s order by created_at,event_id for update skip locked',(replay,)).fetchall()
    delivered=[]
    def ack(err,msg):
        if not err: delivered.append(msg.key().decode())
    for e in pending:
        data={k:v for k,v in e.items() if k!='published_at'}
        producer.produce(topic,key=e['event_id'].encode(),value=json.dumps(data,default=str,ensure_ascii=False).encode(),on_delivery=ack)
    if producer.flush(30) or len(delivered)!=len(pending): raise IOError('Incomplete Kafka delivery. Retry using unchanged event IDs.')
    db.execute('update outbox set published_at=now() where event_id=any(%s) and published_at is null',(delivered,))
    return len(delivered)

def check(db,broker,topic):
    c=Consumer({'bootstrap.servers':broker,'group.id':'bank4-audit','enable.auto.commit':False})
    try:
        partition=TopicPartition(topic,0)
        start,end=c.get_watermark_offsets(partition,timeout=10)
        c.assign([TopicPartition(topic,0,start)])
        events={}; deadline=time.monotonic()+30
        cursor=start
        while cursor<end and time.monotonic()<deadline:
            msg=c.poll(1)
            if msg is None: continue
            if msg.error(): raise IOError(msg.error())
            data=json.loads(msg.value())
            key=msg.key().decode()
            if key!=data['event_id'] or (key in events and data!=events[key]): raise ValueError('Event conflict')
            events[key]=data
            cursor=msg.offset()+1
        expected={r['event_id']:r['payload'] for r in db.execute('select event_id,payload from outbox')}
        assert cursor==end and {k:v['payload'] for k,v in events.items()}==expected
        return dict(topic=topic,partition=0,start=start,end=end,distinct=len(events),duplicates=end-start-len(events))
    finally: c.close()
if __name__=='__main__':
    broker=os.getenv('BANK4_BROKER','127.0.0.1:39094')
    topic=os.getenv('BANK4_TOPIC','bank4.events.v1')
    with connect() as db: n=publish(db,broker,topic)
    with connect() as db:
        out=check(db,broker,topic)
        out['published']=n
        save('kafka.json',out)
        print(out)
