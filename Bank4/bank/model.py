"""One prespecified pipeline. Select operating point before opening test labels."""
import json, sys, joblib
from datetime import datetime,timedelta
import numpy as np
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.metrics import confusion_matrix, average_precision_score, precision_score, recall_score
from .common import DATA, OUT, digest, rows, save

FEATURES = ['actions_last_month','actions_prev_month','charges_last_month_ils','charges_prev_month_ils',
            'days_since_last_action','open_service_cases_at_cutoff']
TARGET = 'account_closed_within_30d'
SEED = 42
VERSION='logit-v1'
FV='cube-v1'
def matrix(records):
    return np.array([[float(r[k]) if r[k] not in ('',None) else np.nan for k in FEATURES] for r in records])

def partition(data, name, manifest):
    ds=[r for r in data if r['dataset_split']==name]
    assert len(ds)==manifest['split_counts'][name]
    for r in ds:
        cutoff=datetime.fromisoformat(r['as_of'])
        end=datetime.fromisoformat(r['outcome_window_end'])
        assert r['as_of']==manifest['split_as_of'][name] and (end-cutoff)==timedelta(days=30)
        assert r['is_active_at_cutoff']==r['followup_complete']=='true'
        assert int(bool(r['closed_at']) and cutoff<=datetime.fromisoformat(r['closed_at'])<end)==int(r[TARGET])
    return matrix(ds), np.array([int(r[TARGET]) for r in ds])

def scores(y,p,t):
    pred=p>=t
    return {'n':len(y),'prevalence':float(y.mean()),'confusion_tn_fp_fn_tp':confusion_matrix(y,pred,labels=[0,1]).ravel().tolist(),
            'precision':float(precision_score(y,pred,zero_division=0)), 'recall':float(recall_score(y,pred,zero_division=0)),
            'average_precision':float(average_precision_score(y,p))}

def train():
    data=rows('churn_training')
    manifest=json.loads((DATA/'churn_dataset_manifest.json').read_text())
    assert FEATURES==manifest['model_feature_columns']==[r['feature_name'] for r in rows('feature_dictionary')]
    assert len({r['historical_customer_id'] for r in data})==len(data)==1200
    assert not {r['historical_customer_id'] for r in data}&{r['customer_id'] for r in rows('customers')}
    X,y=partition(data,'TRAIN',manifest)
    V,z=partition(data,'VALIDATION',manifest)
    model=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),LogisticRegression(random_state=SEED,max_iter=1000)).fit(X,y)
    dummy=DummyClassifier(strategy='prior',random_state=SEED).fit(X,y)
    def choose(p):
        # Review time is finite. At equal loss, prefer the higher threshold.
        def loss(t):
            return int(3*((p<t)&(z==1)).sum()+((p>=t)&(z==0)).sum())
        return min([i/100 for i in range(1,101)],key=lambda t:(loss(t),-t))
    vp=model.predict_proba(V)[:,1]
    t=choose(vp)
    dt=choose(dummy.predict_proba(V)[:,1])
    spec=dict(features=FEATURES,seed=SEED,model_version=VERSION,feature_version=FV,threshold=t,dummy_threshold=dt,
              validation=scores(z,vp,t),objective='minimize 3*FN + FP on validation; ties favor fewer reviews',
              train_n=len(y),train_rate=float(y.mean()),python=sys.version.split()[0],sklearn=sklearn.__version__,
              dataset_sha256=digest(DATA/'churn_training.csv'))
    frozen=OUT/'frozen.json'
    if frozen.exists():
        saved=json.loads(frozen.read_text())
        # Patch versions are provenance. Still verify every fitted metric and input fingerprint.
        if saved.get("python","").split(".")[:2] == spec["python"].split(".")[:2]:
            saved["python"]=spec["python"]
        if spec!=saved:
            raise ValueError('This version is frozen. Do not tune on TEST.')
        if (OUT/'test.json').exists() and (OUT/'model.joblib').is_file():
            return json.loads((OUT/'test.json').read_text())
    save('frozen.json',spec)
    joblib.dump(model,OUT/'model.joblib')
    T,w=partition(data,'TEST',manifest)
    result={'logistic':scores(w,model.predict_proba(T)[:,1],t),'dummy':scores(w,dummy.predict_proba(T)[:,1],dt),
            'model_sha256':digest(OUT/'model.joblib')}
    save('test.json',result)
    return result

if __name__=='__main__':
    print(train())
