"""Local-only Gradio station. Never accept a browser-supplied principal."""
import asyncio,json,secrets,hmac,os
from html import escape
from pathlib import Path
os.environ['GRADIO_ANALYTICS_ENABLED']='False'
import gradio as gr
from .common import connect,PRIVATE,ROOT,OUT,rows
from .graph import authorize
from .workflow import get_operation_status,NOW, no_response
from .team import run,QUESTIONS

CSS="""
.gradio-container{max-width:1100px!important;direction:rtl;text-align:right}
.bank{background:#102e44;color:#fff;padding:22px;border-radius:14px;font:17px/1.6 Arial}
.bank h1{color:#89eedc;font-size:25px;margin:0}
.bank p{margin:6px 0}
.bank article{padding:12px;background:#eef8f7;color:#102e44;border-radius:8px}
.bank details{margin-top:15px}.bank summary{cursor:pointer}
.bank bdi{direction:ltr;unicode-bidi:isolate}.bank pre{white-space:pre-wrap;color:inherit;direction:ltr;text-align:left;font-size:13px}
"""
LABEL={'OFFER':'אפשר להציג טיוטה לנציג','NO_SAVING':'אין חיסכון בתרחיש הזה','LOW_RISK':'מתחת לסף. אין לפנות ביוזמתנו',
'CONTACT_BLOCKED':'אין הרשאה לפנייה','SERVICE_FIRST':'יש לטפל בפניית השירות קודם','TERMS_BLOCKED':'אין התאמה בין המחירון לתנאים',
'INACTIVE':'חשבון לא פעיל','CLARIFY':'נדרש בירור לפני הצעה','CHANGE_SCHEDULED':'השינוי תוזמן לחודש הבא',
'CUSTOMER_DECLINED':'ההצעה נדחתה. התוכנית נשמרה ונפתח תיק שימור','AWAITING_CUSTOMER':'ממתין להחלטת הלקוח',
'NEEDS_CLARIFICATION':'נדרש בירור. לאחר בירור יש ליצור הצעה חדשה','REP_REJECTED':'הנציג דחה את הטיוטה','EXPIRED':'פג תוקף','PENDING_REP_REVIEW':'ממתין לאישור נציג','NO_RESPONSE':'אין תשובה'}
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
    if not request or not request.username: raise gr.Error('נדרשת הזדהות')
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
    help_text=('בחרו לקוח ושירות לפי בקשת ההשוואה, הפעילו את הצוות ובדקו את הראיות לפני יצירת טיוטה.' if rep
               else 'אפשר לבקש השוואה בלבד. הצעה שאושרה על ידי הנציג תופיע בהמשך העמוד לאחר רענון.')
    return ('### '+('נציג' if rep else 'לקוח')+' · '+who+'\n\n'+help_text,
            gr.update(choices=customers,value=customers[0] if customers else None),
            gr.update(choices=ids,value=selected),queue,inquiries,gr.update(visible=rep),gr.update(visible=not rep),
            gr.update(visible=who in ('R002','R004')),default,gr.update(visible=rep),gr.update(visible=bool(ids)))

def inquiry(pid,request:gr.Request):
    who=actor(request)
    if pid not in ('P01','P02','P03'): raise gr.Error('שירות לא תקין')
    if not who.startswith('C'): raise gr.Error('רק לקוח יכול לבקש השוואה')
    with connect() as db:
        db.execute('insert into inquiries(customer_id,product_id) values(%s,%s) on conflict do nothing',(who,pid))
    return f'נרשמה בקשת השוואה עבור {who} בשירות {pid}. לא אושר שינוי. אפשר להתנתק ולעבור לנציג.'

def requested(who,cid,pid):
    with connect() as db:
        authorize(db,who,cid)
        return bool(db.execute('select 1 from inquiries where customer_id=%s and product_id=%s',(cid,pid)).fetchone())

def count(q):
    if q is None: return None
    if q<0 or q!=int(q) or q>10000: raise gr.Error('הכמות חייבת להיות מספר שלם בטווח 0–10000')
    return int(q)

async def inspect(cid,pid,q,question,request:gr.Request):
    who=actor(request)
    req=requested(who,cid,pid)
    res=await run(who,cid,pid,req,count(q),question=question[:500])
    data=res['assessment']; risk=data['risk']; s=data['sim']; state=res['operation']['state']
    sources=''.join('<p><bdi>'+escape(r['chunk_id'])+'</bdi> · שורה '+str(r['line'])+'</p><p>'+escape(r['text']).replace('\n','<br>')+'</p>' for r in data['sources'])
    text=f"""<div class="bank"><h1>{LABEL[state]}</h1><p><bdi>{cid} · {pid}</bdi> · סיכון משוער {risk['risk_score']:.1%} · סף {risk['threshold']:.0%} · <bdi>{risk['model_version']}</bdi></p>
    <p>הציון מבוסס על נתונים סינתטיים עד 1 בדצמבר 2026. הוא אינו מוכיח שהלקוח יעזוב או שהמחיר הוא הסיבה.</p>
    <article>בנובמבר נרשמו {s['previous']['quantity']} פעולות בעלות {s['previous']['total_charge_ils']} ₪.
    בהנחת {s['quantity']} פעולות לחודש לפי <bdi>{s['basis']}</bdi> העלות ב־<bdi>{s['current']}</bdi> היא {s['costs'][s['current']]} ₪.
    התוכנית הזולה בתרחיש הזה היא <bdi>{s['best']}</bdi> בעלות {s['costs'][s['best']]} ₪.
    הפער המשוער הוא {s['saving']} ₪ לחודש. שינוי בכמות עשוי לשנות את התוצאה.</article>
    <p>{QUESTIONS[res['operation']['question_key']]}</p>
    <details><summary>תנאים ומקורות</summary>{sources}</details><details><summary>מדדים, גרף ותחשיב</summary><pre>{escape(json.dumps([risk['features'],data['graph'],s['costs']],indent=2))}</pre></details></div>"""
    return text, (who,cid,pid,count(q),req) if state=='OFFER' else None,gr.update(visible=state=='OFFER')

async def draft(state,cid,pid,q,request:gr.Request):
    who=actor(request)
    req=requested(who,cid,pid)
    if state!=(who,cid,pid,count(q),req): raise gr.Error('נדרש ניתוח מאושר ועדכני')
    result=await run(who,cid,pid,req,count(q),command='draft')
    oid=result['operation']['offer_id']
    ids=load(request)[2]['choices']
    return gr.update(choices=ids,value=oid),None,gr.update(visible=True),gr.update(visible=False),'טיוטה נוצרה. עברו להצעה בהמשך העמוד ובדקו את המספרים לפני אישור.'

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
    <p>עבור {o['forecast_quantity']} פעולות בחודש לפי <bdi>{o['forecast_basis']}</bdi> מעבר מ־<bdi>{o['current_plan_id']}</bdi>
    ל־<bdi>{o['proposed_plan_id']}</bdi> מוריד את העלות מ־{o['current_cost_ils']} ₪ ל־{o['proposed_cost_ils']} ₪.</p>
    <article>חיסכון משוער {o['estimated_monthly_savings_ils']} ₪ לחודש. אין הבטחה לחיסכון אם השימוש ישתנה.
    תחילה ב־{o['effective_at'].date()}. תוקף ההצעה עד {o['expires_at'].isoformat()}.
    אין חיוב מיידי. ניתן לבטל בסוף חודש ללא קנס. המכסה אינה נצברת.</article>
    <details><summary>תנאי המחיר בגרסה {o['terms_version']}</summary>{terms}</details></div>""",oid,gr.update(visible=is_rep),gr.update(visible=is_client),gr.update(visible=who==o['details']['rep'] and o['status']=='AWAITING_CUSTOMER'))

def handler(code):
    async def apply(oid,shown,reason,permission,dnc,request:gr.Request):
        who=actor(request)
        if not oid or oid!=shown: raise gr.Error('יש לפתוח את ההצעה לפני החלטה')
        if code in ('REP_REJECTED','NEEDS_CLARIFICATION') and not (reason or '').strip():
            raise gr.Error('יש להזין סיבה לדחייה או לבירור')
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
            note+=' · ההחלטה נשמרה. יצוא הראיות ממתין לרענון.'
        return note,*show(oid,request)
    return apply

def handle_case(case_id,note,request:gr.Request):
    who=actor(request)
    if not note.strip(): raise gr.Error('נדרש סיכום וצעד הבא')
    with connect() as db:
        changed=db.execute("""update retention_cases t set service_summary=t.service_summary||E'\\n'||%s,updated_at=now(),
            case_status=case when case_status='OPEN' then 'IN_PROGRESS' else case_status end
            from retention_representatives r where t.assigned_retention_rep_id=r.representative_id and t.branch_id=r.branch_id
            and r.active and r.skill='RETENTION' and r.representative_id=%s and t.retention_case_id=%s returning t.case_status""",
            (note,who,case_id)).fetchone()
        if not changed: raise gr.Error('אין הרשאה לתיק')
    from .export import export_operational
    if os.getenv('BANK4_FIXTURE')!='1': export_operational()
    return 'התיעוד נשמר. לא בוצעה פנייה.'

def build():
    with gr.Blocks(title='Bank4 · שימור לקוחות',analytics_enabled=False) as ui:
        gr.HTML('<div class="bank" dir="rtl"><h1>עמדת שימור לקוחות</h1><p>סביבת לימוד · 2 בדצמבר 2026 · כל הלקוחות והחיובים סינתטיים</p></div>')
        with gr.Row():
            identity=gr.Markdown()
            gr.HTML('<div dir="rtl" style="padding:12px 0"><a style="font-weight:bold" href="/logout?all_session=false" target="_self">התנתקות והחלפת תפקיד ↗</a></div>')
        refresh=gr.Button('רענון לקוחות, בקשות והצעות')
        with gr.Accordion('בקשות השוואה מלקוחות',open=True):
            inquiries=gr.JSON(show_label=False)
        with gr.Row():
            cid=gr.Dropdown(label='לקוח מורשה',choices=[])
            pid=gr.Dropdown(label='שירות',choices=[('P01 · העברה דיגיטלית','P01'),('P02 · אישור דיגיטלי','P02'),('P03 · טיפול נציג','P03')],value='P01')
            quantity=gr.Number(label='כמות צפויה · השאירו ריק לשימוש בנתוני הלקוח',value=None,precision=0,visible=False)
        ask=gr.Button('בקשת השוואה לשירות הנבחר',visible=False,variant='primary')
        message=gr.Textbox(label='מצב הפעולה',interactive=False,rtl=True)
        ask.click(inquiry,pid,message)
        with gr.Column(visible=False) as workspace:
            question=gr.Textbox(label='שאלה משלימה על השימוש או תנאי המוצר',rtl=True,value='האם קיימת חלופה מועילה?')
            state=gr.State(None)
            analyze=gr.Button('בדיקת נתונים והפעלת צוות ADK',variant='primary')
            preview=gr.HTML()
            create=gr.Button('יצירת טיוטה לתהליך האישור',visible=False,variant='primary')
            analyze.click(inspect,[cid,pid,quantity,question],[preview,state,create])
        with gr.Column(visible=False) as decisions:
            gr.Markdown('### הצעות והחלטות')
            oid=gr.Dropdown(label='הצעה שמורה · בדקו לקוח, שירות ומזהה הצעה',choices=[])
            shown=gr.State(None)
            offer=gr.HTML()
            create.click(draft,[state,cid,pid,quantity],[oid,state,decisions,create,message])
            with gr.Column(visible=False) as rep_panel:
                rep_reason=gr.Textbox(label='נימוק · חובה בדחייה או בבירור',rtl=True)
                with gr.Row():
                    accept_rep=gr.Button('נציג · אשר הצעה',variant='primary')
                    reject_rep=gr.Button('נציג · דחה הצעה')
                    clarify=gr.Button('דרוש בירור')
            with gr.Column(visible=False) as client_panel:
                reason=gr.Textbox(label='סיבת דחייה · רשות',rtl=True)
                permission=gr.Radio([('לא נמסרה רשות','UNKNOWN'),('הסכמה לשיחה','ALLOWED'),('אין רשות','DENIED')],label='רשות לשיחת המשך במקרה של דחייה בלבד',value='UNKNOWN')
                dnc=gr.Checkbox(label='אל תפנו אליי')
                with gr.Row():
                    accept_client=gr.Button('לקוח · קבלת ההצעה',variant='primary')
                    reject_client=gr.Button('לקוח · דחיית ההצעה')
            timeout=gr.Button('נציג · סיום ללא תשובה',visible=False)
            oid.change(show,oid,[offer,shown,rep_panel,client_panel,timeout])
            for button,code,why in [(clarify,'NEEDS_CLARIFICATION',rep_reason),(accept_rep,'REP_APPROVED',rep_reason),(reject_rep,'REP_REJECTED',rep_reason),
                                    (accept_client,'CUSTOMER_ACCEPTED',reason),(reject_client,'CUSTOMER_DECLINED',reason),(timeout,'NO_RESPONSE',rep_reason)]:
                button.click(handler(code),[oid,shown,why,permission,dnc],[message,offer,shown,rep_panel,client_panel,timeout],api_name=code.lower())
        with gr.Column(visible=False) as retention:
            gr.Markdown('### תור שימור')
            queue=gr.JSON(label='תיקים שהוקצו לנציג המחובר')
            case=gr.Textbox(label='מזהה תיק')
            note=gr.Textbox(label='סיכום טיפול וצעד הבא',rtl=True)
            gr.Button('שמירת תיעוד').click(handle_case,[case,note],message)
        for event in [ui.load,refresh.click]:
            event(load,outputs=[identity,cid,oid,queue,inquiries,workspace,ask,retention,pid,quantity,decisions])
    return ui
if __name__=='__main__':
    setup()
    users=credentials()
    def login(user,password):
        return user in users and hmac.compare_digest(users[user].encode(),password.encode())
    build().launch(auth=login,server_name='127.0.0.1',server_port=int(os.getenv('BANK4_PORT','7864')),share=False,
                   auth_message='<div dir="rtl" style="text-align:right"><h2>Bank4 · כניסה לעמדת השימור</h2><p>לבדיקת המסלול הראשון היכנסו כלקוח C001. לאחר בקשת ההשוואה עברו לנציג R001.</p><p>הסיסמה האישית לכל תפקיד נמצאת בקובץ ההדגמה המקומי demo.tsv.</p></div>',css=CSS,
                   blocked_paths=[str(PRIVATE),str(ROOT/'.env'),str(OUT)],footer_links=[])
