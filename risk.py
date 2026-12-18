"""Reproducible synthetic data, multinomial logistic regression and local explanations."""
import csv
import json
import hashlib
from pathlib import Path
import numpy as np

ROOT = Path(__file__).parent / 'model'
TYPES = ['Home','Personal','Vehicle','Education','Business','Gold']
LABELS = ['Low','Intermediate','High']
FIELDS = ['category','amount','months','income','existing','balance','credit','late','obligations']
NAMES = ['Requested amount','Loan duration','Monthly income','Existing loans','Bank balance',
         'Demo credit score','Late payments','Existing instalments','Payment to income',
         'Balance coverage'] + [t+' loan' for t in TYPES]


def generate(n=9000):
    g = np.random.default_rng(704)
    for _ in range(n):
        kind = int(g.integers(6))
        income = int(g.integers(180, 2000))*100
        months = int(g.choice([6,12,24,36,48,60,84,120,180,240]))
        amount = max(10000, round(min(20000000, income*months*g.uniform(.035,.78))/1000)*1000)
        existing = int(g.integers(5))
        obligations = int(income*existing*g.uniform(.025,.11))
        balance = int(g.lognormal(.05,1)*income)
        credit = int(g.integers(480,891))
        late = int(g.binomial(12, .025+(880-credit)/1500))
        burden = (amount/months + obligations)/income
        # These noisy labels define a fictional training population only.
        latent = (3*(burden-.5) + (710-credit)/158 + .26*(late-2) + .14*(existing-2)
                  - .47*(np.log1p(balance/income)-.75) + [-.2,.18,0,-.09,.21,-.17][kind]
                  + .15*np.log(months/36) + g.normal(0,.46))
        yield [TYPES[kind],amount,months,income,existing,balance,credit,late,obligations,
               LABELS[int(latent>-.55)+int(latent>.76)]]


def features(row):
    category = row['category']
    a,m,i,e,b,c,l,o = [float(row[k]) for k in FIELDS[1:]]
    return [np.log(a),np.log(m),np.log(i),e,np.log1p(b),c,l,np.log1p(o),
            (a/m+o)/i,np.log1p(b/i)] + [int(category==t) for t in TYPES]


def softmax(x):
    z = np.exp(x-x.max(axis=-1,keepdims=True))
    return z/z.sum(axis=-1,keepdims=True)


def train():
    ROOT.mkdir(exist_ok=True)
    data = ROOT/'sample.csv'
    with data.open('w',newline='') as out:
        w = csv.writer(out)
        w.writerow(FIELDS+['risk'])
        w.writerows(generate())
    with data.open() as stream:
        rows = list(csv.DictReader(stream))
    x = np.array([features(r) for r in rows])
    y = np.array([LABELS.index(r['risk']) for r in rows])
    cut = int(len(x)*.8)
    mean,std = x[:cut].mean(0),x[:cut].std(0)
    z = np.c_[(x-mean)/std,np.ones(len(x))]
    weights = np.zeros((z.shape[1],3))
    targets = np.eye(3)[y[:cut]]
    for step in range(1100):
        grad = z[:cut].T @ (softmax(z[:cut]@weights)-targets)/cut
        weights -= .32*(grad+.00035*weights)
    predictions = (z[cut:]@weights).argmax(1)
    matrix = np.zeros((3,3),dtype=int)
    np.add.at(matrix,(y[cut:],predictions),1)
    meta = dict(training=cut,holdout=len(predictions),accuracy=float((y[cut:]==predictions).mean()),
                confusion=matrix.tolist(),classes=LABELS,features=NAMES,dataset=hashlib.sha256(data.read_bytes()).hexdigest())
    (ROOT/'weights.json').write_text(json.dumps(dict(mean=mean.tolist(),std=std.tolist(),
                                                      weights=weights.tolist(),meta=meta),indent=2))
    print(meta)


class RiskModel:
    def __init__(self):
        raw = (ROOT/'weights.json').read_bytes()
        params = json.loads(raw)
        self.version = hashlib.sha256(raw).hexdigest()[:16]
        self.mean,self.std,self.weights = [np.array(params[k]) for k in ('mean','std','weights')]
        self.meta = params['meta']

    def predict(self,row):
        z = (np.array(features(row))-self.mean)/self.std
        p = softmax(np.r_[z,1]@self.weights)
        top = int(np.argmax(p))
        # Exact additive contributions to log(P(high)/P(low)) against training means.
        delta = z*(self.weights[:-1,2]-self.weights[:-1,0])
        factors = [dict(name=NAMES[j],effect=round(float(delta[j]),3))
                   for j in np.argsort(-abs(delta))[:4]]
        direction = 'higher' if factors[0]['effect']>0 else 'lower'
        return dict(label=LABELS[top],probabilities=[round(float(v)*100,2) for v in p],
                    confidence=round(float(p[top])*100,1),factors=factors,version=self.version,
                    explanation=f"The strongest influence comes from {factors[0]['name'].lower()}. This factor shifts the odds of high versus low risk {direction} than the training baseline.",
                    inputs={k:row[k] for k in FIELDS})


if __name__ == '__main__':
    train()
    model = RiskModel()
    examples = []
    for e,b,c,l,o in [(0,210000,834,0,0),(2,60000,704,2,12000),(4,8000,523,6,24000)]:
        examples.append(model.predict(dict(zip(FIELDS,['Personal',450000,24,65000,e,b,c,l,o]))))
    (ROOT/'predictions.json').write_text(json.dumps(examples,indent=2))
    print([p['label'] for p in examples])
