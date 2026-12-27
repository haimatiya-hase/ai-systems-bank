from datetime import datetime,timezone
import re, requests
from .common import connect, save, ROOT, CUT

def authorize(db,rep,cid):
    row=db.execute('''select c.* from customers c join service_representatives r on c.branch_id=r.branch_id
        where r.active and r.representative_id=%s and c.customer_id=%s and
        (c.assigned_representative_id=r.representative_id or exists
          (select 1 from retention_cases t where t.customer_id=c.customer_id and t.assigned_retention_rep_id=r.representative_id and t.case_status!='CLOSED'))''',(rep,cid)).fetchone()
    if not row: raise PermissionError('No assigned customer in this branch')
    return row

def query_customer_graph(db,rep,cid,name,at=CUT):
    c=authorize(db,rep,cid)
    if name not in ('risk','profile','plans','blocks','route','inference'): raise ValueError('Unknown query')
    if not re.fullmatch('C[0-9]{3}',cid) or not re.fullmatch('B[0-9]{3}',c['branch_id']): raise ValueError('Invalid internal key')
    if not at.tzinfo: raise ValueError('UTC time required')
    at=at.astimezone(timezone.utc)
    q='PREFIX : <https://bank4.example/>\nPREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n'+(ROOT/'graph'/(name+'.rq')).read_text()
    for k,v in {'@CUT':'"2026-12-01T00:00:00Z"^^xsd:dateTime','@C':f'<https://bank4.example/Customer/{cid}>',
                '@B':f'<https://bank4.example/Branch/{c["branch_id"]}>','@AT':f'"{at.strftime("%Y-%m-%dT%H:%M:%SZ")}"^^xsd:dateTime',
                '@DAY':f'"{at.date()}"^^xsd:date'}.items():
        q=q.replace(k,v)
    port=58085 if db.info.dbname=='bank4_fixture' else 58084
    res=requests.post(f'http://127.0.0.1:{port}/sparql' ,data={'query':q},headers={'Accept':'application/sparql-results+json'},timeout=30)
    if not res.ok: raise RuntimeError(name+' '+res.text[:450])
    return dict(query=name,customer_id=cid,branch_id=c['branch_id'],as_of=CUT.isoformat(),at=at.isoformat(),
                rows=[{k:v['value'] for k,v in r.items()} for r in res.json()['results']['bindings']])
if __name__=='__main__':
    with connect() as db:
        results=[]
        for name in ['inference','profile','risk','plans','blocks','route']:
            rep,cid=('R002','C005') if name=='blocks' else ('R001','C001')
            item=query_customer_graph(db,rep,cid,name,datetime.fromisoformat('2027-01-01T00:00:00Z') if name=='plans' else CUT)
            results.append(item)
            print(name,len(item['rows']),item['rows'][:1])
        try: authorize(db,'R003','C001')
        except PermissionError: results.append({'cross_branch':'blocked'})
        else: raise RuntimeError('Authorization failure')
        save('graph.json',results)
