from decimal import Decimal
from datetime import date, datetime, timezone
from .common import connect,save

def cost(plan,q):
    if type(q)!=int or q<0: raise ValueError('Use a nonnegative integer')
    return plan['monthly_fee_ils']+max(q-plan['included_quantity'],0)*plan['rate']

def catalog(db,product,at):
    records=db.execute("""select p.*,coalesce(p.overage_unit_price_ils,s.unit_price_ils) rate
         from pricing_plans p cross join products s where s.product_id=%s and (p.plan_id='PAYG' or p.covered_product_id=s.product_id)
         and p.active and s.active and p.catalog_version=s.catalog_version
         and %s::date between p.valid_from and p.valid_to and %s::date between s.valid_from and s.valid_to""",(product,at,at)).fetchall()
    return {r['plan_id']:r for r in records}

def assignment(db,cid,pid,at,lock=False):
    a=db.execute("""select * from customer_products where customer_id=%s and product_id=%s and
         effective_from<=%s and (effective_to is null or effective_to>%s)"""+(' for update' if lock else ''),(cid,pid,at,at)).fetchone()
    if not a: raise ValueError('No assignment')
    return a

def calculate_bill(db,cid,pid,month):
    start=datetime.strptime(month,'%Y-%m').replace(tzinfo=timezone.utc)
    a=assignment(db,cid,pid,start)
    plan=catalog(db,pid,start)[a['plan_id']]
    if (plan['terms_version'],plan['catalog_version'])!=(a['terms_version'],a['catalog_version']): raise ValueError('Version mismatch')
    q=db.execute("""select coalesce(sum(quantity),0) n from purchases where customer_id=%s and product_id=%s
        and purchased_at>=%s and purchased_at<%s+interval '1 month' and purchase_kind='SERVICE_UNIT' and status='COMPLETED'""",
        (cid,pid,start,start)).fetchone()['n']
    return dict(assignment_id=a['assignment_id'],quantity=q,plan_id=a['plan_id'],total_charge_ils=cost(plan,q))

def verify(db):
    results=[]
    for bill in db.execute('select * from billing_history order by billing_id').fetchall():
        calc=calculate_bill(db,bill['customer_id'],bill['product_id'],bill['billing_period'])
        if any(bill[k]!=v for k,v in calc.items()): raise ValueError(bill['billing_id'])
        results.append(dict(billing_id=bill['billing_id'],**calc))
    total=sum(b['total_charge_ils'] for b in results)
    if len(results)!=90 or total!=db.execute('select sum(total_amount_ils) n from purchases').fetchone()['n']: raise ValueError('Totals differ')
    return dict(total_ils=total,verified=len(results),bills=results)
if __name__=='__main__':
    with connect() as db:
        result=verify(db)
        save('billing.json',result)
        print(result['verified'],result['total_ils'])
