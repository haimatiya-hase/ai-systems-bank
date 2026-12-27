"""Cross-check reported values against the measured runs, without retraining."""
from bank.common import OUT, ROOT, DATA, digest
import json
import re

def load(name):
    return json.loads((OUT/name).read_text())

def test_confusion_and_model_artifact():
    report=(ROOT/'Report_HE.html').read_text()
    data=load('test.json')
    assert digest(OUT/'model.joblib') == data['model_sha256']
    assert digest(DATA/'churn_training.csv') == load('frozen.json')['dataset_sha256']
    for model in ['logistic','dummy']:
        matrix=data[model]['confusion_tn_fp_fn_tp']
        assert sum(matrix)==data[model]['n']==240
        assert ' / '.join(map(str,matrix)) in report
    assert all((ROOT/path).is_file() for path in re.findall(r'href="([^"]+)"',report))

def test_acceptance_rate_and_source():
    customer=[r for r in load('operational/decisions.json') if r['actor_type']=='CUSTOMER']
    assert len(customer)==2
    assert sum(r['decision']=='CUSTOMER_ACCEPTED' for r in customer)==1
    assert '50%' in (ROOT/'Report_HE.html').read_text()
    a=load('comparison.json')
    assert sum(r['expected']==r['decision'] for r in a)==17
    assert all(r['state']==r['expected'] for r in a)
