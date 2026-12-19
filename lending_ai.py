"""Four independent random forests for synthetic lending experiments."""
import json
from functools import lru_cache

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split

FEATURES = {
    'borrower': ('average_balance current_balance income expenses existing_debt emi savings '
                 'on_time_rate previous_loans repaid_loans missed dti amount months').split(),
    'business': ('turnover revenue operating_expenses profit margin liabilities debt_equity '
                 'cash_flow on_time_rate missed amount months').split(),
    'lender': ('individual bank business available balance income obligations lent active '
               'completed defaulted performance stability').split(),
    'transaction': ('borrower_score borrower_risk repayment capacity obligations lender_score '
                    'lender_risk available commitments reliability principal rate months installment '
                    'capacity_gap funding_gap preference_gap').split(),
}


def samples(kind):
    rng = np.random.default_rng(440 + list(FEATURES).index(kind))
    n = 4200
    u = lambda a=0, b=1: rng.uniform(a, b, n)
    amount, months = u(10000, 1600000), u(6, 120)
    if kind == 'borrower':
        income, balance, debt, missed = u(18000, 230000), u(2000, 900000), u(0, 1200000), u(0, 9)
        expenses, emi, history, previous = income*u(.15, .9), debt*u(.005, .055), u(.4, 1), u(0, 10)
        dti = emi/income
        x = [balance*u(.65, 1.3), balance, income, expenses, debt, emi, income-expenses-emi,
             history, previous, previous*history, missed, dti, amount, months]
        pressure = (emi+amount/months)/income
        signal = 2.8 - 3.6*pressure - 1.6*expenses/income - .36*missed + 1.1*history + .18*np.log1p(balance/income)
    elif kind == 'business':
        turnover = u(250000, 65000000)
        revenue = turnover*u(.65, 1)
        expenses, liabilities = revenue*u(.45, 1.15), revenue*u(.05, 1.3)
        profit, ratio, history, missed = revenue-expenses, u(.1, 5), u(.45, 1), u(0, 8)
        cash = profit*u(.35, 1.25)/12
        x = [turnover, revenue, expenses, profit, profit/revenue, liabilities, ratio, cash,
             history, missed, amount, months]
        signal = .8 + 4*profit/revenue - 1.9*liabilities/revenue - .19*ratio + 1.7*history - .22*missed - 1.4*amount/(months*(abs(cash)+10000))
    elif kind == 'lender':
        types = rng.integers(0, 3, n)
        available, lent = u(10000, 50000000), u(0, 30000000)
        obligations, active, completed, defaulted = u(0, 2200000), u(0, 65), u(0, 170), u(0, 22)
        history, stability = completed/(completed+defaulted+1), u(.15, 1)
        x = [types==0, types==1, types==2, available, np.where(types==0,u(10000,3000000),np.nan),
             np.where(types==0,u(15000,400000),np.nan), obligations, lent, active, completed,
             defaulted, history, stability]
        signal = 4.5*history + 2*stability - 3.25 - 1.5*obligations/(available+1000000) - active/70 + .35*(types==1)
    else:
        repayment, reliability = u(.02, .99), u(.08, .99)
        capacity, available, obligations, commitments = u(1000, 110000), u(5000, 3800000), u(0, 50000), u(0, 2200000)
        rate, preference = u(1, 36), u(0, 25)
        monthly = rate/1200
        installment = amount*monthly/(-np.expm1(-months*np.log1p(monthly)))
        cap_gap, fund_gap = installment/(capacity+1), amount/(available+1)
        x = [repayment*1000, 2-np.digitize(repayment,[.45,.72]), repayment, capacity, obligations,
             reliability*1000, 2-np.digitize(reliability,[.45,.72]), available, commitments, reliability,
             amount, rate, months, installment, cap_gap, fund_gap, preference]
        signal = 3.5*repayment + 2.4*reliability - 1.65*cap_gap - 1.7*fund_gap - .075*preference - 1.6
    probability = 1/(1+np.exp(-np.clip(signal, -30, 30)))
    return np.column_stack(x), (u() < probability).astype(int)


@lru_cache(maxsize=4)
def trained(kind):
    x, y = samples(kind)
    a,b,c,d = train_test_split(x,y,test_size=.25,stratify=y,random_state=42)
    model = RandomForestClassifier(n_estimators=64,min_samples_leaf=12,max_depth=10,random_state=42)
    model.fit(a,c)
    metrics = dict(train=len(c),test=len(d),accuracy=round(accuracy_score(d,model.predict(b)),4),
                   roc_auc=round(roc_auc_score(d,model.predict_proba(b)[:,1]),4))
    return model, np.nanmedian(a,axis=0), metrics


def assess(kind, values):
    model, baseline, _ = trained(kind)
    fields = FEATURES[kind]
    vector = np.array([values.get(key,np.nan) for key in fields],dtype=float)
    score = float(model.predict_proba([vector])[0,1])
    # Compare individual inputs with training medians, keeping missing/inapplicable inputs missing.
    variants = np.tile(vector,(len(fields),1))
    for index, value in enumerate(vector):
        if np.isfinite(value) and fields[index] not in ('individual','bank','business'):
            variants[index,index] = baseline[index]
    effects = score-model.predict_proba(variants)[:,1]
    drivers = sorted(zip(fields,effects),key=lambda pair:-abs(pair[1]))[:4]
    factors = [dict(name=name.replace('_',' ').title(),effect=round(float(effect)*100,2)) for name,effect in drivers]
    level = 'Low' if score>=.72 else 'Medium' if score>=.45 else 'High'
    return dict(score=round(score*1000),risk=level,probability=round(score,4),factors=factors,
                explanation='Effects compare this prediction with a training median for each applicable input. '
                            'Positive effects increase the estimated favorable outcome. Synthetic model only.',
                version=f'{kind}-rf-v1')


if __name__=='__main__':
    print(json.dumps({kind:trained(kind)[2] for kind in FEATURES},indent=2))
