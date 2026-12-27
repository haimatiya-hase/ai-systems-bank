"""Exercise the running Gradio server with synthetic logins, no purchase decisions."""
from pathlib import Path
from gradio_client import Client
import json
def client(name):
    users=dict(line.split('\t') for line in Path('.private/demo.tsv').read_text().splitlines())
    return Client('http://127.0.0.1:7864/',auth=(name,users[name]),verbose=False)
rep=client('R001')
info=rep.predict(api_name='/load')
assert [r[0] for r in info[1]['choices']]==['C001','C002','C003']
customer=client('C001')
assert customer.predict(api_name='/load')[1]['choices']==[['C001','C001']]
other=client('R003')
assert 'C001' not in str(other.predict(api_name='/load')[1])
html=rep.predict('C001','P01',None,'האם הסיכון מצדיק פנייה יזומה?',api_name='/inspect')
assert '29' in str(html) and 'מתחת לסף' in str(html),str(html)[:160]
Path('output/ui_smoke.json').write_text(json.dumps(dict(verified_roles=['R001','C001','R003'],live_analysis='C001',decisions_written=0,html=html),ensure_ascii=False,indent=2))
print('Gradio access, roles and local ADK analysis passed')
