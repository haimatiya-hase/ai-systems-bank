"""Only server-authenticated principals may enter these commands. One transaction per command."""
import json
from uuid import uuid4
from datetime import datetime,timedelta,timezone
from psycopg.types.json import Jsonb
from .common import CUT
from .trace import direct
from .billing import cost,catalog,calculate_bill,assignment
from .graph import authorize,query_customer_graph
from .retrieval import retrieve_product_terms

NOW=datetime.fromisoformat('2026-12-02T10:00:00Z')
def next_month(t):
    return (t.replace(day=28)+timedelta(days=4)).replace(day=1,hour=0,minute=0,second=0,microsecond=0)

def event(db,key,kind,data):
    db.execute('insert into outbox(event_id,kind,payload) values(%s,%s,%s)',(key,kind,Jsonb(json.loads(json.dumps(data,default=str)))))

def predict_churn(db,cid):
    return db.execute('''select r.*,f.features from risk_scores r join feature_snapshots f using(customer_id,as_of,feature_version)
    where customer_id=%s and as_of=%s order by computed_at desc limit 1''',(cid,CUT)).fetchone()

def simulate_plan_cost(db,cid,pid,now=NOW,q=None,trace=direct):
    effective=next_month(now)
    a=assignment(db,cid,pid,now)
    c=db.execute('select * from customers where customer_id=%s',(cid,)).fetchone()
    prior=trace("calculate_bill",calculate_bill,db,cid,pid,'2026-11')
    basis='customer-confirmed'
    if q is None:
        if pid=='P01' and c['expected_monthly_transfers'] is not None and c['preference_recorded_at']<=now:
            basis='declared'; q=c['expected_monthly_transfers']
        else:
            basis='November 2026'; q=prior['quantity']
    plans=catalog(db,pid,effective)
    current=a['plan_id']
    amounts={k:cost(v,q) for k,v in plans.items()}
    best=min(amounts,key=lambda k:(amounts[k],k!=current))
    return dict(customer=cid,product=pid,quantity=q,basis=basis,previous=prior,assignment=a,
                current=current,best=best,costs=amounts,saving=amounts[current]-amounts[best],effective=effective)

def assessment(db,rep,cid,pid,now=NOW,q=None,level='C',requested=False,trace=direct):
    c=authorize(db,rep,cid)
    risk=trace("predict_churn",predict_churn,db,cid)
    sim=trace("simulate_plan_cost",simulate_plan_cost,db,cid,pid,now,q,trace=trace)
    d=dict(sim=sim,risk=risk,level=level,requested=requested,sources=[],graph={})
    blocked=db.execute('select 1 from contact_blocks where customer_id=%s',(cid,)).fetchone()
    if c['account_status']!='ACTIVE': d['decision']='INACTIVE'
    elif blocked or (not requested and not c['marketing_consent']): d['decision']='CONTACT_BLOCKED'
    elif db.execute('''select 1 from service_cases where customer_id=%s and opened_at<%s and
         (resolved_at is null or resolved_at>=%s) and requires_resolution_before_marketing''',(cid,now,now)).fetchone(): d['decision']='SERVICE_FIRST'
    elif not requested and risk['risk_score']<risk['threshold']: d['decision']='LOW_RISK'
    elif sim['saving']<=0: d['decision']='NO_SAVING'
    else: d['decision']='OFFER'
    if level in ('B','C'):
        plans=catalog(db,pid,sim['effective'])
        result=trace("retrieve_product_terms",retrieve_product_terms,'מחירים ומכסות '+sim['best'],sim['effective'].date(),pid,plans)
        policy=trace("retrieve_policy",retrieve_product_terms,'שתי החלטות נפרדות ואישור הנציג',sim['effective'].date(),policy=True)
        if any(r['status']!='supported' for r in (result,policy)):
            d['decision']='TERMS_BLOCKED'
        else:
            d['sources']=[next(r for r in result['top3'] if r['title']=='מחירים ומכסות'),policy['top3'][0]]
    if level=='C':
        for name in ['profile','risk','plans','blocks','route']:
            d['graph'][name]=trace("graph:"+name,query_customer_graph,db,rep,cid,name,sim['effective'] if name=='plans' else now)['rows']
        g=d['graph']
        if not g['profile'] or not g['blocks']: raise ValueError('Missing graph context')
        if any(r.get('required')=='true' for r in g['blocks']): d['decision']='SERVICE_FIRST'
        if d['decision']=='OFFER' and sim['best']!='PAYG' and not any(
            r['plan'].endswith('/'+sim['best']) and r['product'].endswith('/'+pid) for r in g['plans']):
            d['decision']='TERMS_BLOCKED'
    return d

def create_offer(db,rep,cid,pid,now=NOW,q=None,requested=False):
    db.execute('select 1 from customers where customer_id=%s for update',(cid,))
    review=assessment(db,rep,cid,pid,now,q,requested=requested)
    if review['decision']!='OFFER': raise ValueError(review['decision'])
    s=review['sim']; a=s['assignment']; plan=catalog(db,pid,s['effective'])[s['best']]
    if a['effective_to']: raise ValueError('Change already scheduled')
    offer='OF-'+uuid4().hex[:16]
    context={'rep':rep,'sources':review['sources'],'requested':requested,'risk':review['risk']['assessment_id'],
             'plan':plan,'current':catalog(db,pid,s['effective'])[s['current']],'graph':review['graph']}
    db.execute("""insert into offers values(%s,1,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'PENDING_REP_REVIEW',%s)""",
       (offer,cid,pid,a['assignment_id'],a['row_version'],s['current'],s['best'],plan['catalog_version'],plan['terms_version'],
        review['sources'][1]['policy_version'],now,s['quantity'],s['basis'],s['costs'][s['current']],s['costs'][s['best']],s['saving'],
        s['effective'],min(now+timedelta(days=7),s['effective'])))
    db.execute('insert into offer_context values(%s,1,%s)',(offer,Jsonb(json.loads(json.dumps(context,default=str)))))
    event(db,offer,'OFFER_CREATED',dict(offer_id=offer,offer_version=1,customer_id=cid,product_id=pid))
    return offer

def get_operation_status(db,actor,oid,version=1,lock=False):
    r=db.execute("""select o.*,x.details from offers o join offer_context x using(offer_id,offer_version)
                    where offer_id=%s and offer_version=%s"""+(' for update' if lock else ''),(oid,version)).fetchone()
    if not r or actor not in (r['customer_id'],r['details']['rep']): raise PermissionError('Offer access denied')
    if actor==r['details']['rep']: authorize(db,actor,r['customer_id'])
    elif r['status'] in ('PENDING_REP_REVIEW','REP_REJECTED','NEEDS_CLARIFICATION'): raise PermissionError('Not released')
    return r

def _change(db,o,rep,ref,now):
    oid=o['offer_id']; v=o['offer_version']; cid=o['customer_id']; pid=o['product_id']
    a=assignment(db,cid,pid,now,True)
    if (a['assignment_id'],a['row_version'],a['effective_to'])!=(o['current_assignment_id'],o['expected_assignment_version'],None):
        raise ValueError('Stale assignment')
    if not db.execute("""select 1 from human_decisions r join human_decisions c using(offer_id,offer_version)
      where r.decision='REP_APPROVED' and c.decision='CUSTOMER_ACCEPTED' and r.actor_id=%s and c.actor_id=%s
      and c.evidence_reference=%s and offer_id=%s and offer_version=%s""",(rep,cid,ref,oid,v)).fetchone():
        raise PermissionError('Two matching approvals required')
    new='CP-'+oid; at=o['effective_at']
    db.execute('update customer_products set effective_to=%s,row_version=row_version+1 where assignment_id=%s',(at,a['assignment_id']))
    db.execute("""insert into customer_products values(%s,%s,%s,%s,%s,null,'SCHEDULED',%s,%s,%s,%s,%s,%s,%s,%s)""",
               (new,cid,pid,o['proposed_plan_id'],at,a['row_version']+1,o['catalog_version'],o['terms_version'],oid,v,ref,rep,now))
    order=db.execute("""insert into plan_change_orders values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'SCHEDULED',%s,null,%s,%s,%s,%s) returning *""",
        ('CH-'+oid,'OP-'+oid,cid,pid,a['assignment_id'],new,a['plan_id'],o['proposed_plan_id'],oid,v,ref,rep,at,now,
         f'change:{oid}:{v}',o['catalog_version'],o['terms_version'],a['row_version'])).fetchone()
    event(db,'schedule:'+oid,'CHANGE_SCHEDULED',order)
    return 'CHANGE_SCHEDULED'

def _case(db,o,c,now,reason,permission,dnc):
    oid=o['offer_id']; cid=c['customer_id']
    if dnc:
        db.execute('insert into contact_blocks values(%s,%s) on conflict do nothing',(cid,now))
        db.execute("update retention_cases set do_not_contact=true,case_status='CONTACT_BLOCKED',requested_callback_at=null where customer_id=%s and case_status!='CLOSED'",(cid,))
    blocked=bool(db.execute('select 1 from contact_blocks where customer_id=%s',(cid,)).fetchone())
    status='CONTACT_BLOCKED' if blocked or permission=='DENIED' else ('OPEN' if permission=='ALLOWED' else 'WAITING_CONTACT_PERMISSION')
    graph=query_customer_graph(db,o['details']['rep'],cid,'route',now)
    candidates=sorted({row['rep'].rsplit('/',1)[-1] for row in graph['rows'] if row.get('rep')})
    route=db.execute("""select r.representative_id from retention_representatives r join service_representatives s using(representative_id,branch_id)
        where r.active and s.active and r.skill='RETENTION' and r.branch_id=%s and r.representative_id=any(%s) order by routing_priority,representative_id limit 1""",(c['branch_id'],candidates)).fetchone()
    rep=route['representative_id'] if route else None
    db.execute("update offer_context set details=details || %s where offer_id=%s and offer_version=%s",
               (Jsonb({'routing':dict(graph,selected=rep)}),oid,o['offer_version']))
    summary=f"{o['current_plan_id']} → {o['proposed_plan_id']}, {o['forecast_quantity']} units ({o['forecast_basis']}), ILS {o['estimated_monthly_savings_ils']} estimated saving. Customer declined."
    case=db.execute("""insert into retention_cases values(%s,%s,%s,%s,%s,%s,'CUSTOMER_DECLINED',%s,%s,%s,%s,%s,null,null,%s,%s,%s,%s) returning *""",
        ('RC-'+oid,cid,c['branch_id'],rep,oid,o['offer_version'],reason,status,permission,blocked,c['preferred_channel'],now,now,summary,o['details']['risk'])).fetchone()
    event(db,'case:'+oid,'RETENTION_CASE_CREATED',{k:case[k] for k in ['retention_case_id','branch_id','customer_id','case_status','offer_id']})
    return 'CUSTOMER_DECLINED'

def record_human_decision(db,actor,oid,decision,reason=None,permission='UNKNOWN',dnc=False,now=NOW,version=1):
    o=get_operation_status(db,actor,oid,version,True)
    cid=o['customer_id']; rep=o['details']['rep']
    role='REP' if actor==rep else 'CUSTOMER'
    options={'REP':['REP_APPROVED','REP_REJECTED','NEEDS_CLARIFICATION'],'CUSTOMER':['CUSTOMER_ACCEPTED','CUSTOMER_DECLINED']}
    if decision not in options[role] or permission not in ('UNKNOWN','ALLOWED','DENIED'):
        raise PermissionError('Invalid decision for this identity')
    reason=(reason or '').strip() or None
    if decision in ('REP_REJECTED','NEEDS_CLARIFICATION') and not reason: raise ValueError('Reason required')
    old=db.execute('select decision from human_decisions where offer_id=%s and offer_version=%s and actor_type=%s',(oid,version,role)).fetchone()
    if old:
        if old['decision']!=decision: raise ValueError('Decision already recorded')
        return o['status']
    expected='PENDING_REP_REVIEW' if role=='REP' else 'AWAITING_CUSTOMER'
    if o['status']!=expected or now<o['created_at']: raise ValueError('Invalid transition')
    if now>=o['expires_at']:
        db.execute("update offers set status='EXPIRED' where offer_id=%s and offer_version=%s",(oid,version))
        event(db,'expiry:'+oid,'EXPIRED',{'offer_id':oid})
        return 'EXPIRED'
    db.execute('select 1 from customers where customer_id=%s for update',(cid,))
    c=authorize(db,rep,cid)
    if decision in ('REP_APPROVED','CUSTOMER_ACCEPTED'):
        db.execute('lock table pricing_plans, products in share mode')
        pid=o['product_id']
        s=assessment(db,rep,cid,pid,now,o['forecast_quantity'] if o['forecast_basis']=='customer-confirmed' else None,requested=o['details']['requested'])
        quote=s['sim']; plans=catalog(db,pid,o['effective_at'])
        if (s['decision']!='OFFER' or quote['best']!=o['proposed_plan_id'] or quote['quantity']!=o['forecast_quantity']
            or quote['effective']!=o['effective_at'] or quote['saving']!=o['estimated_monthly_savings_ils']
            or quote['assignment']['row_version']!=o['expected_assignment_version']
            or any(json.loads(json.dumps(plans[o[col]],default=str))!=o['details'][key] for key,col in [('plan','proposed_plan_id'),('current','current_plan_id')])
            or [r['sha256'] for r in s['sources']]!=[r['sha256'] for r in o['details']['sources']]):
            raise ValueError('Stale offer. Create a new offer and obtain new approvals.')
    ref='DEC-'+uuid4().hex
    db.execute('insert into human_decisions values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
               (ref,oid,version,role,actor,decision,reason,now,ref,permission,dnc))
    event(db,ref,decision,dict(offer_id=oid,version=version,actor=actor,decided_at=now))
    if decision=='CUSTOMER_ACCEPTED': state=_change(db,o,rep,ref,now)
    elif decision=='CUSTOMER_DECLINED': state=_case(db,o,c,now,reason,permission,dnc)
    else: state='AWAITING_CUSTOMER' if decision=='REP_APPROVED' else decision
    db.execute('update offers set status=%s where offer_id=%s and offer_version=%s',(state,oid,version))
    return state

def apply_due(db,now):
    orders=db.execute("""update plan_change_orders set status='APPLIED',applied_at=%s where effective_at<=%s
        and status='SCHEDULED' returning *""",(now,now)).fetchall()
    for o in orders:
        db.execute("update customer_products set status='ENDED' where assignment_id=%s",(o['old_assignment_id'],))
        db.execute("update customer_products set status='ACTIVE' where assignment_id=%s",(o['new_assignment_id'],))
        event(db,'applied:'+o['operation_id'],'CHANGE_APPLIED',o)
    return len(orders)

def no_response(db,rep,oid,now):
    o=get_operation_status(db,rep,oid,1,True)
    if rep!=o['details']['rep'] or o['status']!='AWAITING_CUSTOMER': raise PermissionError()
    status='EXPIRED' if now>=o['expires_at'] else 'NO_RESPONSE'
    db.execute('update offers set status=%s where offer_id=%s and offer_version=1',(status,oid))
    event(db,'timeout:'+oid,status,{'offer_id':oid,'time':now})
    return status
