"""Synthetic decisions only. Every test transaction rolls back."""
import pytest
from bank.workflow import *
from bank.billing import verify
from bank.common import connect
from bank.retrieval import evaluate
from bank.model import FEATURES

@pytest.fixture()
def db(baseline):
    conn=baseline
    try: yield conn
    finally:
        conn.rollback()

def draft(db):
    return create_offer(db,'R001','C001','P01',requested=True)
def approved(db):
    oid=draft(db)
    assert record_human_decision(db,'R001',oid,'REP_APPROVED')=='AWAITING_CUSTOMER'
    return oid
def test_low(db):
    assert assessment(db,'R001','C001','P01')['decision']=='LOW_RISK'
    assert assessment(db,'R002','C004','P01',requested=True)['decision']=='NO_SAVING'
    assert assessment(db,'R002','C005','P01')['decision']=='SERVICE_FIRST'
    assert assessment(db,'R003','C007','P01')['decision']=='CONTACT_BLOCKED'
def test_prices(db):
    assert verify(db)['verified']==90
    p=catalog(db,'P01',NOW)['TRANSFER8']
    assert [cost(p,q) for q in [0,4,8,10]]==[35,35,35,51]
    assert simulate_plan_cost(db,'C001','P01')['saving']==29
def test_rep(db):
    oid=draft(db)
    with pytest.raises(ValueError): record_human_decision(db,'R001',oid,'REP_REJECTED')
    assert record_human_decision(db,'R001',oid,'REP_REJECTED','fixture')=='REP_REJECTED'
    with pytest.raises(PermissionError): get_operation_status(db,'C001',oid)
@pytest.mark.parametrize('permission,dnc,status',[('ALLOWED',False,'OPEN'),('DENIED',False,'CONTACT_BLOCKED'),('UNKNOWN',False,'WAITING_CONTACT_PERMISSION'),('ALLOWED',True,'CONTACT_BLOCKED')])
def test_decline(db,permission,dnc,status):
    oid=approved(db)
    for _ in range(2):
        assert record_human_decision(db,'C001',oid,'CUSTOMER_DECLINED',permission=permission,dnc=dnc)=='CUSTOMER_DECLINED'
    case,=db.execute('select * from retention_cases where offer_id=%s',(oid,)).fetchall()
    assert case['case_status']==status and case['assigned_retention_rep_id']=='R002' and case['decline_reason'] is None
    assert assignment(db,'C001','P01',next_month(NOW))['plan_id']=='PAYG'
def test_accept_and_retry(db):
    a,b=approved(db),approved(db)
    for _ in range(2):
        assert record_human_decision(db,'C001',a,'CUSTOMER_ACCEPTED')=='CHANGE_SCHEDULED'
    with pytest.raises(ValueError): record_human_decision(db,'C001',b,'CUSTOMER_ACCEPTED')
    assert calculate_bill(db,'C001','P01','2026-12')['plan_id']=='PAYG'
    assert calculate_bill(db,'C001','P01','2027-01')['total_charge_ils']==35
    assert apply_due(db,NOW)==0 and apply_due(db,next_month(NOW))==1 and apply_due(db,next_month(NOW))==0
    assert verify(db)['verified']==90
def test_stale(db):
    oid=approved(db)
    db.execute("update pricing_plans set monthly_fee_ils=40 where plan_id='TRANSFER8'")
    with pytest.raises(ValueError): record_human_decision(db,'C001',oid,'CUSTOMER_ACCEPTED')
def test_expiry(db):
    assert no_response(db,'R001',approved(db),NOW+timedelta(days=1))=='NO_RESPONSE'
    assert record_human_decision(db,'C001',approved(db),'CUSTOMER_ACCEPTED',now=NOW+timedelta(days=8))=='EXPIRED'
def test_denied(db):
    oid=draft(db)
    with pytest.raises(PermissionError): assessment(db,'R004','C001','P01')
    with pytest.raises(PermissionError): record_human_decision(db,'C002',oid,'CUSTOMER_ACCEPTED')
    with pytest.raises(PermissionError): record_human_decision(db,'R001',oid,'CUSTOMER_ACCEPTED')
def test_retrieval():
    assert all(r['passed'] for r in evaluate())
    assert not set(FEATURES)&{'account_closed_within_30d','closed_at','customer_id','dataset_split'}

def test_failure_rolls_back(db,monkeypatch):
    from bank import workflow
    oid=approved(db)
    real=workflow.event
    def fault(conn,key,kind,data):
        real(conn,key,kind,data)
        if kind=='CHANGE_SCHEDULED': raise RuntimeError('fixture interruption')
    with monkeypatch.context() as mp:
        mp.setattr(workflow,'event',fault)
        with pytest.raises(RuntimeError),db.transaction():
            record_human_decision(db,'C001',oid,'CUSTOMER_ACCEPTED')
    assert get_operation_status(db,'C001',oid)['status']=='AWAITING_CUSTOMER'
    assert assignment(db,'C001','P01',next_month(NOW))['plan_id']=='PAYG'
    assert record_human_decision(db,'C001',oid,'CUSTOMER_ACCEPTED')=='CHANGE_SCHEDULED'

def test_unassigned_queue(db):
    oid=approved(db)
    db.execute("update retention_representatives set active=false where branch_id='B001'")
    record_human_decision(db,'C001',oid,'CUSTOMER_DECLINED')
    assert db.execute('select assigned_retention_rep_id from retention_cases where offer_id=%s',(oid,)).fetchone()['assigned_retention_rep_id'] is None

def test_stale_assignment(db):
    oid=approved(db)
    db.execute("update customer_products set row_version=row_version+1 where customer_id='C001' and product_id='P01'")
    with pytest.raises(ValueError): record_human_decision(db,'C001',oid,'CUSTOMER_ACCEPTED')

def test_fixture_graph():
    from bank.common import OUT
    path=OUT/'fixture/evidence.json'
    if not path.exists(): pytest.skip('Run the isolated fixture first')
    fx=json.loads(path.read_text())
    assert fx['decisions']=='AUTOMATED TEST ONLY'
    assert fx['bills']['2027-01']['total_charge_ils']=='35.00'
    assert len(fx['route']['rows'])==1
    assert {r['plan'].split('/')[-1] for r in fx['after']['rows'] if r['product'].endswith('/P01')}=={'TRANSFER8'}

def test_updated_quantity_new_offer_no_carried_approval(db):
    old=approved(db)
    assert simulate_plan_cost(db,'C001','P01',q=2)['saving']==0
    with pytest.raises(ValueError,match='NO_SAVING'):
        create_offer(db,'R001','C001','P01',q=2,requested=True)
    new=create_offer(db,'R001','C001','P01',q=7,requested=True)
    assert old!=new
    assert get_operation_status(db,'R001',new)['status']=='PENDING_REP_REVIEW'
    assert db.execute("select count(*) n from human_decisions where offer_id=%s",(new,)).fetchone()['n']==0
    with pytest.raises((ValueError,PermissionError)):
        record_human_decision(db,'C001',new,'CUSTOMER_ACCEPTED')

def test_no_response_does_not_create_customer_decision(db):
    oid=approved(db)
    no_response(db,'R001',oid,NOW+timedelta(days=1))
    assert not db.execute("select 1 from human_decisions where offer_id=%s and actor_type='CUSTOMER'",(oid,)).fetchone()
    assert not db.execute('select 1 from retention_cases where offer_id=%s',(oid,)).fetchone()
    assert not db.execute('select 1 from plan_change_orders where offer_id=%s',(oid,)).fetchone()

def test_representative_rejection_side_effects(db):
    oid=draft(db)
    record_human_decision(db,'R001',oid,'REP_REJECTED','Incorrect volume')
    assert not db.execute('select 1 from retention_cases where offer_id=%s',(oid,)).fetchone()
    assert not db.execute('select 1 from plan_change_orders where offer_id=%s',(oid,)).fetchone()
    assert db.execute('select decision from human_decisions where offer_id=%s',(oid,)).fetchall()==[{'decision':'REP_REJECTED'}]
