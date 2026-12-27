"""Local test only. Isolate all workflow writes inside a single rolled-back transaction."""
from contextlib import contextmanager
import os,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bank import common,team,ui_en as ui
from gradio_client import Client
from unittest.mock import patch

@contextmanager
def sandbox(db):
    @contextmanager
    def isolated():
        with db.transaction():
            yield db
    with patch.object(ui,'connect',isolated),patch.object(team,'connect',isolated),patch.dict(os.environ,{'BANK4_FIXTURE':'1'}):
        yield

def main():
    db=common.connect()
    db.execute('select 1')
    users=ui.credentials()
    demo=ui.build()
    url='http://127.0.0.1:57864/'
    def client(name):
        return Client(url,auth=(name,users[name]),verbose=False)
    try:
        with sandbox(db):
            demo.launch(server_name='127.0.0.1',server_port=57864,auth=lambda u,p:users.get(u)==p,prevent_thread_lock=True,share=False,quiet=True,css=ui.CSS)
            rep=client('R001')
            log=[]
            for cid,pid,decision,expected in [('C001','P01','/customer_accepted','CHANGE_SCHEDULED'),('C003','P02','/customer_declined','CUSTOMER_DECLINED')]:
                customer=client(cid)
                print('start',cid,flush=True)
                customer.predict(api_name='/load')
                customer.predict(pid,api_name='/inquiry')
                rep.predict(api_name='/load')
                data=rep.predict(cid,pid,None,'Is there a better plan?',api_name='/inspect')
                assert 'Ready for a representative' in str(data),str(data)[:110]
                result=rep.predict(cid,pid,None,api_name='/draft')
                oid=result[0]['value']
                print('draft',cid,flush=True)
                rep.predict(oid,api_name='/show')
                rep.predict(oid,'','UNKNOWN',False,api_name='/rep_approved')
                customer.predict(api_name='/load')
                customer.predict(oid,api_name='/show')
                customer.predict(oid,'','UNKNOWN',False,api_name=decision)
                status=db.execute('select status from offers where offer_id=%s',(oid,)).fetchone()['status']
                assert status==expected,(status,expected)
                log.append(dict(customer=cid,service=pid,expected=expected,actual=status))
                print('passed',cid,status,flush=True)
            common.save('fixture/ui_en_sandbox.json',dict(disclosure='Automated Gradio test, rolled back. No human approvals.',cases=log))
    finally:
        db.rollback()
        db.close()
        demo.close()
if __name__=='__main__':main()
