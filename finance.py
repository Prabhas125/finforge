"""Validated synthetic profiles, financial inference, and lender matching."""
import json
import re

import bank
from contract import quote
from ledger import digest, now
from lending_ai import assess


BANK_FIELDS = dict(
    average_balance=0,current_balance=0,income=0,expenses=0,existing_debt=0,emi=0,
    previous_loans=0,repaid_loans=0,missed=0,on_time=12,turnover=0,revenue=0,
    operating_expenses=0,liabilities=0,equity=0,cash_flow=0,years=0)
LENDING_FINANCIALS = dict(capital=0,lent=0,active=0,completed=0,defaulted=0,obligations=0,
                          stability=50,active_lending_amount=0)
LENDER_FIELDS = dict(min_amount=10000,max_amount=20000000,preferred_bps=1200,min_months=3,max_months=360)
RISK_INDEX={'Low':0,'Medium':1,'High':2}


def profile(user):
    return json.loads(user['profile'])


def borrower(user):
    return user['role']=='borrower'


def lender(user):
    return user['role']=='lender' or (borrower(user) and profile(user).get('dual') is True)


def kind(user):
    return profile(user).get('kind','Individual')


def lender_type(user):
    return profile(user).get('lender_type','Business' if kind(user)=='Business' else 'Individual')


def bounded(payload, key, minimum, maximum):
    from service import integer, Problem
    try:
        return integer(payload.get(key),minimum,maximum)
    except Problem as exc:
        raise Problem(f'Check {key.replace("_"," ")}. {exc}') from None


def demo_identifier(value, prefix):
    from service import check
    check(isinstance(value,str) and re.fullmatch(prefix+r'-DEMO-[A-Z0-9-]{2,24}',value),
          {'ACCT':'Demo bank account must start with ACCT-DEMO-. Leave it blank to assign one automatically.',
           'ORG':'Demo company ID must start with ORG-DEMO-. Leave it blank to assign one automatically.',
           'ID':'Demo identity ID must start with ID-DEMO-. Leave it blank to assign one automatically.'}.get(prefix,
           f'Use a synthetic identifier starting with {prefix}-DEMO-.'))
    return value


def normalize_registration_references(payload):
    """Keep identity and bank references distinct, including old-form input."""
    from service import check
    data=dict(payload)
    for field in ('identity','account_number'):
        value=data.get(field)
        check(value is None or isinstance(value,str),'Use a synthetic text reference or leave it blank.')
        data[field]=(value or '').strip().upper()
    identity=data['identity']
    # A synthetic account number pasted into the optional identity field can
    # be safely interpreted as a requested demo account, never as an identity.
    if identity.startswith('ACCT-DEMO-'):
        account=demo_identifier(identity,'ACCT')
        check(not data['account_number'] or data['account_number']==account,
              'Two different demo bank references were entered. Use only one ACCT-DEMO- reference.')
        data['account_number']=account
        data['identity']=''
    return data


def account_for_registration(db, payload, account_kind):
    from service import check
    if not payload.get('account_number'):
        # A new account is a fictional registry record, not a banking lookup.
        token=digest(['synthetic-account',payload['id']])[:20].upper()
        account='ACCT-DEMO-'+token
        check(not db.get('bank_accounts',account),'Synthetic reference already exists.',409)
        return demo_account(account,account_kind,int(token[:4],16)%12+1)
    account=demo_identifier(payload.get('account_number'),'ACCT')
    row=db.get('bank_accounts',account)
    check(row and row['kind']==account_kind,'Use a preloaded synthetic account number for this profile type.')
    check((payload.get('bank_id') or row['bank_id'])==row['bank_id'],'Bank ID is assigned by the system.')
    check(not db.rows('users',account_number=account),'That synthetic account is already linked.',409)
    return row


def lender_record(data,user):
    from service import check
    bounds={'min_amount':(10000,20000000),'max_amount':(10000,20000000),
            'preferred_bps':(1,3600),'min_months':(3,360),'max_months':(3,360)}
    row={field:bounded(data,field,*bounds.get(field,(0,1000000000))) for field in LENDER_FIELDS}
    check(row['min_amount']<=row['max_amount'] and row['min_months']<=row['max_months'],'Check the lending ranges.')
    check(set(data)<=set(LENDER_FIELDS),'Only offer preferences can be changed here.')
    return dict(uid=user['id'],**row)


def put_owned(db, table, uid, value):
    old=db.get(table,uid)
    if old is None:
        db.put(table,uid,value)
    else:
        old.clear()
        old.update(value)


def bank_values(book,user):
    # Resolve the relationship from the authenticated or routed server-side user.
    row=book.db.get('bank_accounts',user.get('account_number'))
    return row if row and row['bank_id']==user.get('bank_id') else None


def demo_account(number,account_kind,index):
    """Synthetic source records. Values vary by account and are stored before registration."""
    return dict(BANK_FIELDS | LENDING_FINANCIALS,account_number=number,kind=account_kind,
                bank_id='BANK-DEMO-'+{'Individual':'RETAIL','Business':'BUSINESS','Bank':'INSTITUTION'}[account_kind],
                average_balance=140000+index*6000,current_balance=180000+index*4000,
                income=76000+index*1200,expenses=30000+index*400,previous_loans=index%5,
                repaid_loans=index%5,missed=index%4,on_time=12-index%4,
                turnover=9000000+index*110000,revenue=8500000+index*100000,
                operating_expenses=5100000+index*60000,equity=2200000,cash_flow=160000+index*5200,years=4,
                capital=2400000+index*100000,lent=index*44000,completed=index+4,
                defaulted=index%3,stability=70+index%20,summary='Synthetic bank registry')


def seed_accounts(db):
    for typ,base in [('Individual',1000),('Business',2000),('Bank',3000)]:
        for i in range(1,13):
            number=f'ACCT-DEMO-{base+i}'
            if not db.get('bank_accounts',number):
                db.put('bank_accounts',number,demo_account(number,typ,i))


def existing_account(user,previous=None,lending=None):
    """Migrate existing demo records without changing their signed identity fields."""
    uid=user['id']
    old=previous or {}
    number=old.get('account_number') or old.get('account') or f'ACCT-DEMO-{uid.upper()}'
    row=demo_account(number,lender_type(user) if kind(user)=='Business' else 'Individual',0)
    p=profile(user)
    if not previous and p.get('bank'):
        f=bank.lookup(p['bank'])
        row.update(current_balance=f['balance'],average_balance=sum(f['balances'])//len(f['balances']),
                   existing_debt=sum(loan['balance'] for loan in f['loans']),emi=f['obligations'],
                   previous_loans=f['existing'],repaid_loans=0,missed=f['late'],on_time=12-f['late'])
    row.update({k:v for k,v in old.items() if k in BANK_FIELDS or k in ('bank_id','summary')})
    row.update({k:v for k,v in (lending or {}).items() if k in LENDING_FINANCIALS})
    return row


def portfolio(book,uid,exclude=None):
    out=dict(reserved=0,lent=0,active=0,completed=0)
    for loan in book.db.rows('loans'):
        chosen=book.db.get('offers',loan.get('chosen'))
        if not chosen or chosen['lender']!=uid:
            continue
        status=loan['state']
        if loan.get('funded'):
            out['lent']+=loan['amount']
        if status=='Completed':
            out['completed']+=1
        if status=='Active':
            out['active']+=1
        if status in ('Accepted','Active') and loan['id']!=exclude:
            out['reserved']+=loan['amount'] if status=='Accepted' else max(0,loan['amount']-(loan['amount']*loan['paid']//loan['total']))
    return out


def borrower_report(book,user,amount,months):
    from service import check
    bank_row=bank_values(book,user)
    check(bank_row,'No bank account is linked to this profile.')
    f=dict(bank_row)
    liabilities=0
    for loan in book.db.rows('loans',owner=user['id']):
        if loan['state'] in ('Accepted','Active'):
            f['emi']+=round(loan['total']/loan['months'])
            liabilities+=loan['amount']
        elif loan['state']=='Completed':
            f['previous_loans']+=1
            f['repaid_loans']+=1
    f['existing_debt']+=liabilities
    history=f['on_time']/max(1,f['on_time']+f['missed'])
    if kind(user)=='Business':
        profit=f['revenue']-f['operating_expenses']
        debt=f['liabilities']+f['existing_debt']
        values=dict(f,profit=profit,margin=profit/f['revenue'],liabilities=debt,
                    debt_equity=debt/f['equity'] if f['equity'] else float('nan'),
                    on_time_rate=history,amount=amount,months=months)
        result=assess('business',values)
        surplus=min(f['cash_flow'],profit/12)-f['emi']
    else:
        surplus=f['income']-f['expenses']-f['emi']
        result=assess('borrower',dict(f,savings=surplus,on_time_rate=history,
                                     dti=f['emi']/f['income'],amount=amount,months=months))
    # Explicit conservative demo policy, separate from the learned probability.
    capacity=max(0,int(surplus*.45*result['probability']))
    maximum=min(20000000,int(capacity/(quote(100000,months,1200)/months/100000)))
    return dict(result,credit_score=result['score'],repayment_probability=result['probability'],
                default_probability=round(1-result['probability'],4),
                repayment_capacity=capacity,recommended_maximum=maximum)


def lending_available(book,user,exclude=None):
    settings=book.db.get('lender_profiles',user['id']) or LENDER_FIELDS
    account=bank_values(book,user) or LENDING_FINANCIALS
    p=portfolio(book,user['id'],exclude)
    return settings,p,max(0,account['capital']-account['active_lending_amount']-p['reserved'])


def lender_report(book,user):
    settings,p,available=lending_available(book,user)
    from service import check
    f=bank_values(book,user)
    check(f,'No bank account is linked to this lender.')
    typ=lender_type(user)
    completed,defaulted=f['completed']+p['completed'],f['defaulted']
    indicators=dict(individual=int(typ=='Individual'),bank=int(typ=='Bank'),business=int(typ=='Business'),
                    available=available,obligations=f['obligations'],
                    lent=f['lent']+p['lent'],active=f['active']+p['active'],
                    completed=completed,defaulted=defaulted,
                    performance=(completed+1)/(completed+defaulted+2),stability=f['stability']/100)
    if typ=='Individual' and f:
        indicators.update(balance=f['average_balance'],income=f['income'])
        indicators['obligations']+=f['emi']
    result=assess('lender',indicators)
    return dict(result,trust_score=result['score'],reliability_probability=result['probability'],
                financial_stability=result['risk']+' synthetic reliability risk',
                available=available,active=indicators['active'],commitments=p['reserved']+f['active_lending_amount'],
                completed=completed,defaulted=defaulted,lender_type=typ)


def transaction_report(book, borrower_risk, offerer, amount, months, bps, preference):
    lender_risk=lender_report(book,offerer)
    installment=round(quote(amount,months,bps)/months,2)
    values=dict(borrower_score=borrower_risk['score'],borrower_risk=RISK_INDEX[borrower_risk['risk']],
                repayment=borrower_risk['probability'],capacity=borrower_risk['repayment_capacity'],
                obligations=borrower_risk.get('inputs',{}).get('obligations',0),
                lender_score=lender_risk['score'],lender_risk=RISK_INDEX[lender_risk['risk']],
                available=lender_risk['available'],commitments=lender_risk['commitments'],
                reliability=lender_risk['probability'],principal=amount,rate=bps/100,months=months,
                installment=installment,capacity_gap=installment/max(1,borrower_risk['repayment_capacity']),
                funding_gap=amount/max(1,lender_risk['available']),preference_gap=max(0,(bps-preference)/100))
    result=assess('transaction',values)
    funded=lender_risk['available']>=amount
    affordable=installment<=borrower_risk['repayment_capacity']
    suitability={'Low':'Suitable','Medium':'Needs Review','High':'Not Recommended'}[result['risk']]
    if not funded:
        suitability='Not Recommended'
    elif not affordable and suitability=='Suitable':
        suitability='Needs Review'
    explanation=('Lender capital is insufficient.' if not funded else
                 'Estimated EMI exceeds recommended capacity.' if not affordable else
                 'Estimated EMI is within the modeled capacity and funding is available.')
    return dict(result,overall_risk_score=1000-result['score'],suitability=suitability,
                funds_available=funded,within_capacity=affordable,emi=installment,
                explanation=explanation+' '+result['explanation'],lender=lender_risk)


def matches(book,user,borrower_risk,category,amount,months,preference):
    out=[]
    for candidate in book.db.rows('users',status='Approved'):
        if candidate['id']==user['id'] or not lender(candidate):
            continue
        if not profile(candidate).get('modern') and candidate['category']!=category:
            continue
        settings,_,available=lending_available(book,candidate)
        if available<amount or not settings['min_amount']<=amount<=settings['max_amount']:
            continue
        if not settings['min_months']<=months<=settings['max_months']:
            continue
        bps=settings['preferred_bps']
        report=transaction_report(book,borrower_risk,candidate,amount,months,bps,preference)
        out.append(dict(id=candidate['id'],name=candidate['name'],type=lender_type(candidate),
                        bps=bps,months=months,score=report['score'],reason=report['explanation'],assessment=report))
    return sorted(out,key=lambda item:(-item['score'],item['bps'],item['id']))


def record(book,uid,kind,report,loan=None):
    aid=book.db.add('assessments',uid=uid,kind=kind,report=report,created=now(),loan=loan,
                    account_number=book.user(uid).get('account_number'))
    book.event(uid,'Risk assessment reference',loan,assessment=aid,kind=kind,
               reportHash=digest(dict(uid=uid,kind=kind,loan=loan,report=report)))
    return aid
