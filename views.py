"""Role-filtered read projections for the dashboard and document gateway."""
import json
import contract
import finance
from ledger import digest


def visible_doc(book,user,doc):
    if user['role']=='admin' or user['id']==doc['owner']:
        return True
    if not finance.lender(user) or not doc['loan'] or not book.routed(doc['loan'],user['id']):
        return False
    return not doc['lender'] or doc['lender']==user['id']


def verified(book,user):
    proof = json.loads(user['proof'])
    c = proof['claims']
    return (book.chain.valid(c,proof['signature']) and proof['publicKey']==book.chain.public.public_bytes_raw().hex()
            and c['profileHash']==digest(json.loads(user['profile'])) and
            c['subject']==user['id'] and c['role']==user['role'])


def dashboard(book,user):
    uid = user['id']
    lender = finance.lender(user)
    admin = user['role']=='admin'
    loans = []
    blocks = []
    records = book.db.rows('blocks')[::-1]
    for record in book.db.rows('loans')[::-1]:
        loan=dict(record)
        lid = loan['id']
        if not book.allowed(user,loan):
            continue
        as_lender=lender and loan['owner']!=uid
        loan['actingRole']='lender' if as_lender else ('admin' if admin else 'borrower')
        loan['risk'] = json.loads(loan['risk'])
        person = book.user(loan['owner'])
        loan['applicant'] = dict(name=person['name'],occupation=json.loads(person['profile'])['occupation'],
                                 verified=verified(book,person))
        offers = sorted((dict(o,name=book.user(o['lender'])['name']) for o in book.db.rows('offers',loan=lid)),
                        key=lambda o:o['rate'] or 0)
        loan['offers'] = [o for o in offers if not as_lender or o['lender']==uid]
        for o in loan['offers']:
            if o['rate']:
                o['total'] = contract.quote(loan['amount'],loan['months'],o['rate'])
        loan['transfers'] = book.db.rows('transfers',loan=lid)[::-1]
        loan['schedule'] = contract.schedule(loan)
        loan['routed'] = [row['lender'] for row in book.db.rows('routes',loan=lid)]
        if as_lender:
            loan['routed'] = [uid]
            if not any(o['state']=='Accepted' for o in loan['offers']):
                loan.update(chosen=None,transfers=[],schedule={},paid=0,total=0,funded=None)
                if loan['state'] in ['Accepted','Active','Completed']:
                    loan['state']='Closed'
        loans.append(loan)
    lids = {r['id'] for r in loans}
    own_lids={l['id'] for l in loans if l['owner']==uid}
    for block in records:
        row=dict(block)
        if admin or (not row['loan'] and row['actor']==uid) or row['loan'] in lids:
            if lender and row['loan'] not in own_lids and row['actor']!=uid:
                if row['event'] not in ['Application submitted','Risk assessed','Sent for review','Offer accepted',
                                         'Repayment received','Repaid in full','Request closed']:
                    continue
                row['payload']='{}'
            blocks.append(row)
    docs = [d for d in book.db.rows('documents')[::-1] if visible_doc(book,user,d)]
    me = dict(user,profile=json.loads(user['profile']),proof=json.loads(user['proof']),verified=verified(book,user))
    me.update(canBorrow=finance.borrower(user),canLend=lender,kind=finance.kind(user))
    bank=None
    if finance.borrower(user):
        bank=book.finances(uid)
        bank['credit']=finance.borrower_report(book,user,100000,24)['credit_score']
    return dict(me=me,loans=loans,blocks=blocks,docs=docs,model=book.model.meta,
                bank=bank,
                users=[{k:u[k] for k in ('id','name','role','category','status','email','activated')}
                       for u in book.db.rows('users')] if admin else [],
                products=book.db.rows('products'),
                notices=book.db.rows('notices',uid=uid)[::-1],
                verification=book.chain.verify(book.db),
                financeSummary=(dict(businesses=sum(finance.kind(u)=='Business' for u in book.db.rows('users')),
                    businessLoans=sum(finance.kind(book.user(l['owner']))=='Business' for l in loans),
                    riskCounts={k:{level:sum(a['kind']==k and a['report']['risk']==level
                                            for a in book.db.rows('assessments')) for level in finance.RISK_INDEX}
                                for k in ('borrower','business','lender','transaction')}) if admin else {}))
