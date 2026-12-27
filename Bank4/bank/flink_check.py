"""Bounded replay through the Flink SQL client, using a dedicated fixture topic."""
import subprocess,uuid,os,json
from .common import ROOT,OUT,connect,save
from .stream import publish,check

def main():
    os.environ['BANK4_FIXTURE']='1'
    topic='bank4.fixture.'+uuid.uuid4().hex[:10]
    broker='127.0.0.1:39094'
    with connect() as db:
        assert db.info.dbname=='bank4_fixture'
        counts={r['kind']:r['n'] for r in db.execute('select kind,count(*) n from outbox group by kind')}
        assert counts.get('CHANGE_APPLIED')==counts.get('RETENTION_CASE_CREATED')==1
        for _ in range(2): publish(db,broker,topic,True)
        summary=check(db,broker,topic)
    assert summary['duplicates']==summary['distinct']
    ddl=(ROOT/'sql/flink.sql').read_text().split('CREATE VIEW bank4_unique')[0]
    ddl=ddl.replace('bank4.events.v1',topic).replace("pt AS PROCTIME()","partition_id INT METADATA FROM 'partition' VIRTUAL")
    ddl=ddl.replace("'format'='json'","'scan.bounded.mode'='latest-offset','format'='json'")
    sql="""SET 'execution.runtime-mode'='batch';
SET 'execution.target'='local';
SET 'parallelism.default'='1';
SET 'sql-client.execution.result-mode'='tableau';
"""+ddl+"""
SELECT kind, count(*) AS event_count FROM
(SELECT kind,event_id,ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY kafka_offset) AS rn FROM bank4_events) d
WHERE rn=1 GROUP BY kind;
"""
    path=OUT/'fixture/replay.sql'
    path.write_text(sql)
    proc=subprocess.run(['docker','run','--rm','--network','bank4_default','-v',str(path)+':/tmp/replay.sql:ro',
           'flink-lesson-runtime:2.3.0-kafka5.1.0','/opt/flink/bin/sql-client.sh','-f','/tmp/replay.sql'],
           stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=160)
    (OUT/'fixture/flink.log').write_text(proc.stdout)
    actual={}
    for line in proc.stdout.splitlines():
        parts=[s.strip() for s in line.split('|') if s.strip()]
        if len(parts)==2 and parts[1].isdigit():actual[parts[0]]=int(parts[1])
    if proc.returncode or actual!=counts: raise RuntimeError(proc.stdout[-1200:])
    save('fixture/flink.json',dict(mode='bounded test fixture',kafka=summary,actual=actual,expected=counts))
    print(summary,actual)
if __name__=='__main__':main()
