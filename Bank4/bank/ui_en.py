"""Local-only Gradio station. Never accept a browser-supplied principal."""
import asyncio,json,secrets,hmac,os
from html import escape
from pathlib import Path
os.environ['GRADIO_ANALYTICS_ENABLED']='False'
import gradio as gr
from .common import connect,PRIVATE,ROOT,OUT,rows
from .graph import authorize
from .workflow import get_operation_status,NOW, no_response
from .team import run
QUESTIONS=dict(confirm_volume="Is next month’s expected usage still accurate?",review_service="Should we review the open service request first?",clarify_terms="Which terms need clarification?",no_outreach="Do not initiate contact.")

CSS="""
.gradio-container{max-width:920px!important;direction:ltr;text-align:left}
.bank{background:linear-gradient(110deg,#102e44,#0b524f);color:#fff;padding:22px;border-radius:14px;font:17px/1.6 Arial}
.bank h1{color:#89eedc;font-size:25px;margin:0}
.bank p{margin:6px 0}
.bank article{padding:12px;background:#eef8f7;color:#102e44;border-radius:8px}
.bank details{margin-top:15px}.bank summary{cursor:pointer}
.bank bdi{direction:ltr;unicode-bidi:isolate}.bank pre{white-space:pre-wrap;color:inherit;direction:ltr;text-align:left;font-size:13px}
"""
LABEL={'OFFER':'Ready for a representative to review','NO_SAVING':'No savings for this usage','LOW_RISK':'Below threshold. Do not initiate contact',
'CONTACT_BLOCKED':'Contact is restricted','SERVICE_FIRST':'Resolve the service request first','TERMS_BLOCKED':'Pricing and contract terms disagree',
'INACTIVE':'Inactive account','CLARIFY':'More information needed','CHANGE_SCHEDULED':'Plan change scheduled for next month',
'CUSTOMER_DECLINED':'Declined. Current plan retained and a retention case opened','AWAITING_CUSTOMER':'Awaiting customer decision',
'NEEDS_CLARIFICATION':'Clarification required. Create a new offer after review','REP_REJECTED':'Draft rejected by representative','EXPIRED':'Expired','PENDING_REP_REVIEW':'Awaiting representative review','NO_RESPONSE':'No response'}
def credentials():
    path=PRIVATE/'demo.tsv'
    if not path.exists():
        with path.open('x') as f:
            path.chmod(0o600)
            for t,k in [('customers','customer_id'),('service_representatives','representative_id')]:
                for row in rows(t): f.write(row[k]+'\t'+secrets.token_urlsafe(15)+'\n')
    return dict(line.split('\t') for line in path.read_text().splitlines())

def setup():
    with connect() as db:
        db.execute('''create table if not exists inquiries(customer_id text references customers,product_id text references products,
        created_at timestamptz default now(),primary key(customer_id,product_id))''')

def actor(request):
    if not request or not request.username: raise gr.Error('Sign in to continue')
    return request.username

def load(request:gr.Request):
    who=actor(request)
    with connect() as db:
        if who.startswith('R'):
            customers=[r['customer_id'] for r in db.execute("""select customer_id from customers join service_representatives r using(branch_id)
            where r.active and r.representative_id=%s and assigned_representative_id=r.representative_id order by 1""",(who,))]
            offers=db.execute("select o.* from offers o join offer_context x using(offer_id,offer_version) where details->>'rep'=%s and o.customer_id=any(%s) order by o.created_at desc,o.offer_id",(who,customers)).fetchall()
            queue=db.execute("""select retention_case_id,customer_id,case_status,service_summary from retention_cases t
              join retention_representatives r on t.assigned_retention_rep_id=r.representative_id and t.branch_id=r.branch_id
              where r.active and r.skill='RETENTION' and r.representative_id=%s""",(who,)).fetchall()
        else:
            customers=[who]; queue=[]
            offers=db.execute("""select * from offers where customer_id=%s and status not in ('REP_REJECTED','PENDING_REP_REVIEW','NEEDS_CLARIFICATION')""",(who,)).fetchall()
        ids=[(f"{r['customer_id']} · {r['product_id']} · {LABEL.get(r['status'],r['status'])} · {r['offer_id']}",r['offer_id']) for r in offers]
        inquiries=[r for r in db.execute('select customer_id,product_id from inquiries where customer_id=any(%s)',(customers,))]
    rep=who.startswith('R')
    selected=ids[0][1] if len(ids)==1 else None
    if who=='C003': default='P02'
    else: default='P01'
    help_text=('Select a request, run the analysis and check the evidence before creating a draft.' if rep
               else 'Choose a service to compare plans. Refresh to review offers approved by your representative.')
    return ('### '+('Representative' if rep else 'Customer')+' · '+who+'\n\n'+help_text,
            gr.update(choices=customers,value=customers[0] if customers else None),
            gr.update(choices=ids,value=selected),queue,inquiries,gr.update(visible=rep),gr.update(visible=not rep),
            gr.update(visible=who in ('R002','R004')),default,gr.update(visible=rep),gr.update(visible=bool(ids)))

def inquiry(pid,request:gr.Request):
    who=actor(request)
    if pid not in ('P01','P02','P03'): raise gr.Error('Invalid service')
    if not who.startswith('C'): raise gr.Error('Only a customer can request a comparison')
    with connect() as db:
        db.execute('insert into inquiries(customer_id,product_id) values(%s,%s) on conflict do nothing',(who,pid))
    return f'Comparison requested for {who} on {pid}. No change approved. Switch to the representative account.'

def requested(who,cid,pid):
    with connect() as db:
        authorize(db,who,cid)
        return bool(db.execute('select 1 from inquiries where customer_id=%s and product_id=%s',(cid,pid)).fetchone())

def count(q):
    if q is None: return None
    if q<0 or q!=int(q) or q>10000: raise gr.Error('Enter a whole number from 0 to 10000')
    return int(q)

async def inspect(cid,pid,q,question,request:gr.Request):
    who=actor(request)
    req=requested(who,cid,pid)
    res=await run(who,cid,pid,req,count(q),question=question[:500])
    data=res['assessment']; risk=data['risk']; s=data['sim']; state=res['operation']['state']
    sources=''.join('<p><bdi>'+escape(r['chunk_id'])+'</bdi> · Line '+str(r['line'])+'</p><p>'+escape(r['text']).replace('\n','<br>')+'</p>' for r in data['sources'])
    text=f"""<div class="bank"><h1>{LABEL[state]}</h1><p><bdi>{cid} · {pid}</bdi> · Estimated risk {risk['risk_score']:.1%} · Threshold {risk['threshold']:.0%} · <bdi>{risk['model_version']}</bdi></p>
    <p>This estimate uses synthetic data through 1 December 2026. It does not establish intent or cause.</p>
    <article>November usage was {s['previous']['quantity']} transactions costing {s['previous']['total_charge_ils']} ₪.
    For {s['quantity']} transactions per month based on <bdi>{s['basis']}</bdi> the cost of <bdi>{s['current']}</bdi> is {s['costs'][s['current']]} ₪.
    The lowest cost option is <bdi>{s['best']}</bdi> at {s['costs'][s['best']]} ₪.
    Estimated savings are {s['saving']} ₪ per month. Actual savings depend on usage.</article>
    <p>{QUESTIONS[res['operation']['question_key']]}</p>
    <details><summary>Terms and original sources</summary><div dir="rtl">{sources}</div></details><details><summary>Features, graph and calculations</summary><pre>{escape(json.dumps([risk['features'],data['graph'],s['costs']],indent=2))}</pre></details></div>"""
    return text, (who,cid,pid,count(q),req) if state=='OFFER' else None,gr.update(visible=state=='OFFER')

async def draft(state,cid,pid,q,request:gr.Request):
    who=actor(request)
    req=requested(who,cid,pid)
    if state!=(who,cid,pid,count(q),req): raise gr.Error('Run an updated analysis first')
    result=await run(who,cid,pid,req,count(q),command='draft')
    oid=result['operation']['offer_id']
    ids=load(request)[2]['choices']
    return gr.update(choices=ids,value=oid),None,gr.update(visible=True),gr.update(visible=False),'Draft created. Review the amounts below before approving.'

def show(oid,request:gr.Request):
    if not oid: return '',None,gr.update(visible=False),gr.update(visible=False),gr.update(visible=False)
    with connect() as db: o=get_operation_status(db,actor(request),oid)
    who=actor(request)
    is_rep=who==o['details']['rep'] and o['status']=='PENDING_REP_REVIEW'
    is_client=who==o['customer_id'] and o['status']=='AWAITING_CUSTOMER'
    clarification = ""
    if o['status']=='NEEDS_CLARIFICATION':
        with connect() as db:
            row=db.execute("select reason from human_decisions where offer_id=%s and offer_version=%s and decision='NEEDS_CLARIFICATION'",(oid,o['offer_version'])).fetchone()
        if row:
            clarification='<p>'+escape(row['reason'])+'</p>'
    terms=escape(o['details']['sources'][0]['text']).replace('\n','<br>')
    return (f"""<div class="bank"><h1>{LABEL.get(o['status'],o['status'])}</h1>{clarification}
    <p><bdi>{o['customer_id']} · {o['product_id']} · {oid} / v{o['offer_version']}</bdi></p>
    <p>For {o['forecast_quantity']} monthly transactions based on <bdi>{o['forecast_basis']}</bdi> switching from <bdi>{o['current_plan_id']}</bdi>
    to <bdi>{o['proposed_plan_id']}</bdi> reduces costs from {o['current_cost_ils']} ₪ to {o['proposed_cost_ils']} ₪.</p>
    <article>Estimated savings of {o['estimated_monthly_savings_ils']} ₪ per month depend on usage.
    Effective {o['effective_at'].date()}. Offer expires {o['expires_at'].isoformat()}.
    No immediate charge. Cancel at month end without penalty. Unused units expire.</article>
    <details><summary>Price terms, version {o['terms_version']}</summary><div dir="rtl">{terms}</div></details></div>""",oid,gr.update(visible=is_rep),gr.update(visible=is_client),gr.update(visible=who==o['details']['rep'] and o['status']=='AWAITING_CUSTOMER'))

def handler(code):
    async def apply(oid,shown,reason,permission,dnc,request:gr.Request):
        who=actor(request)
        if not oid or oid!=shown: raise gr.Error('Open an offer before deciding')
        if code in ('REP_REJECTED','NEEDS_CLARIFICATION') and not (reason or '').strip():
            raise gr.Error('Reason required for rejection or clarification')
        if code=='NO_RESPONSE':
            with connect() as db: state=no_response(db,who,oid,NOW)
        else:
            result=await run(who,command='decision',oid=oid,decision=code,reason=reason,
                             permission=permission if code=='CUSTOMER_DECLINED' else 'UNKNOWN',
                             dnc=dnc if code=='CUSTOMER_DECLINED' else False)
            state=result['operation']['state']
        note=LABEL[state]
        try:
            from .export import refresh_evidence
            await asyncio.to_thread(refresh_evidence)
        except Exception:
            import logging
            logging.exception('Export delayed; database transaction already committed')
            note+=' · Saved. Evidence export pending.'
        return note,*show(oid,request)
    return apply

def handle_case(case_id,note,request:gr.Request):
    who=actor(request)
    if not note.strip(): raise gr.Error('Enter a summary and next step')
    with connect() as db:
        changed=db.execute("""update retention_cases t set service_summary=t.service_summary||E'\\n'||%s,updated_at=now(),
            case_status=case when case_status='OPEN' then 'IN_PROGRESS' else case_status end
            from retention_representatives r where t.assigned_retention_rep_id=r.representative_id and t.branch_id=r.branch_id
            and r.active and r.skill='RETENTION' and r.representative_id=%s and t.retention_case_id=%s returning t.case_status""",
            (note,who,case_id)).fetchone()
        if not changed: raise gr.Error('Case access denied')
    from .export import export_operational
    if os.getenv('BANK4_FIXTURE')!='1': export_operational()
    return 'Note saved. No contact made.'

def build():
    with gr.Blocks(title='Bank4 · Retention',analytics_enabled=False) as ui:
        gr.HTML('<div class="bank" dir="ltr"><h1>Plan comparison</h1><p>Bank4    /    Retention desk    ·    2 Dec 2026    ·    Synthetic accounts</p></div>')
        with gr.Row():
            identity=gr.Markdown()
            gr.HTML('<div dir="ltr" style="padding:12px 0"><a style="font-weight:bold" href="/logout?all_session=false" target="_self">Switch account ↗</a></div>')
        refresh=gr.Button('Refresh requests and offers')
        with gr.Accordion('Customer requests',open=False):
            inquiries=gr.JSON(show_label=False)
        with gr.Row():
            cid=gr.Dropdown(label='Customer',choices=[])
            pid=gr.Dropdown(label='Service',choices=[('P01 · Digital transfer','P01'),('P02 · Digital certificate','P02'),('P03 · Assisted service','P03')],value='P01')
            quantity=gr.Number(label='Monthly volume (optional)',value=None,precision=0,visible=False)
        ask=gr.Button('Request comparison',visible=False,variant='primary')
        message=gr.Textbox(label='Activity',interactive=False,rtl=False)
        ask.click(inquiry,pid,message)
        with gr.Column(visible=False) as workspace:
            question=gr.Textbox(label='Question about usage or terms',rtl=False,value='Is there a better plan for this usage?')
            state=gr.State(None)
            analyze=gr.Button('Run analysis with ADK',variant='primary')
            preview=gr.HTML()
            create=gr.Button('Create draft offer',visible=False,variant='primary')
            analyze.click(inspect,[cid,pid,quantity,question],[preview,state,create])
        with gr.Column(visible=False) as decisions:
            gr.Markdown('### Offers and decisions')
            oid=gr.Dropdown(label='Select an offer to review',choices=[])
            shown=gr.State(None)
            offer=gr.HTML()
            create.click(draft,[state,cid,pid,quantity],[oid,state,decisions,create,message])
            with gr.Column(visible=False) as rep_panel:
                rep_reason=gr.Textbox(label='Reason for rejection or clarification',rtl=False)
                with gr.Row():
                    accept_rep=gr.Button('Approve offer',variant='primary')
                    reject_rep=gr.Button('Reject draft')
                    clarify=gr.Button('Request clarification')
            with gr.Column(visible=False) as client_panel:
                reason=gr.Textbox(label='Reason for declining (optional)',rtl=False)
                permission=gr.Radio([('Not specified','UNKNOWN'),('Allow call','ALLOWED'),('No permission','DENIED')],label='Follow-up permission if declining',value='UNKNOWN')
                dnc=gr.Checkbox(label='Do not contact me')
                with gr.Row():
                    accept_client=gr.Button('Accept offer',variant='primary')
                    reject_client=gr.Button('Decline offer')
            timeout=gr.Button('Close without response',visible=False)
            oid.change(show,oid,[offer,shown,rep_panel,client_panel,timeout])
            for button,code,why in [(clarify,'NEEDS_CLARIFICATION',rep_reason),(accept_rep,'REP_APPROVED',rep_reason),(reject_rep,'REP_REJECTED',rep_reason),
                                    (accept_client,'CUSTOMER_ACCEPTED',reason),(reject_client,'CUSTOMER_DECLINED',reason),(timeout,'NO_RESPONSE',rep_reason)]:
                button.click(handler(code),[oid,shown,why,permission,dnc],[message,offer,shown,rep_panel,client_panel,timeout],api_name=code.lower())
        with gr.Column(visible=False) as retention:
            gr.Markdown('### Retention queue')
            queue=gr.JSON(label='Assigned cases')
            case=gr.Textbox(label='Case ID')
            note=gr.Textbox(label='Summary and next step',rtl=False)
            gr.Button('Save note').click(handle_case,[case,note],message)
        for event in [ui.load,refresh.click]:
            event(load,outputs=[identity,cid,oid,queue,inquiries,workspace,ask,retention,pid,quantity,decisions])
    return ui
if __name__=='__main__':
    setup()
    users=credentials()
    def login(user,password):
        return user in users and hmac.compare_digest(users[user].encode(),password.encode())
    build().launch(auth=login,server_name='127.0.0.1',server_port=int(os.getenv('BANK4_PORT','7865')),share=False,
                   auth_message='<div dir="ltr" style="text-align:left;padding:18px;background:#12364a;color:white;border-radius:14px"><h2 style="color:#92f5de">Bank4 · Retention desk</h2><p>Start as customer C001. Then switch to representative R001.</p><p>Find your sign-in details in demo.tsv.</p></div>',css=CSS,theme=gr.themes.Soft(primary_hue="teal",neutral_hue="slate"),
                   blocked_paths=[str(PRIVATE),str(ROOT/'.env'),str(OUT)],footer_links=[])
