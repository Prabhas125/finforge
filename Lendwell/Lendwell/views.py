"""Role-filtered read projections for the dashboard and document gateway."""
import json
import contract
from ledger import digest


def visible_doc(book,user,doc):
    if user['role']=='admin' or user['id']==doc['owner']:
        return True
    if user['role']!='lender' or not doc['loan'] or not book.routed(doc['loan'],user['id']):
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
    lender = user['role']=='lender'
    admin = user['role']=='admin'
    loans = []
    blocks = []
    records = book.all('SELECT * FROM blocks ORDER BY height DESC')
    for loan in book.all('SELECT * FROM loans ORDER BY id DESC'):
        lid = loan['id']
        if not book.allowed(user,loan):
            continue
        loan['risk'] = json.loads(loan['risk'])
        person = book.user(loan['owner'])
        loan['applicant'] = dict(name=person['name'],occupation=json.loads(person['profile'])['occupation'],
                                 verified=verified(book,person))
        offers = book.all('SELECT o.*,u.name FROM offers o JOIN users u ON o.lender=u.id WHERE loan=? ORDER BY rate',lid)
        loan['offers'] = [o for o in offers if not lender or o['lender']==uid]
        for o in loan['offers']:
            if o['rate']:
                o['total'] = contract.quote(loan['amount'],loan['months'],o['rate'])
        loan['transfers'] = book.all('SELECT * FROM transfers WHERE loan=? ORDER BY id DESC',lid)
        loan['schedule'] = contract.schedule(loan)
        loan['routed'] = [row['lender'] for row in book.all('SELECT lender FROM routes WHERE loan=?',lid)]
        if lender:
            loan['routed'] = [uid]
            if not any(o['state']=='Accepted' for o in loan['offers']):
                loan.update(chosen=None,transfers=[],schedule={},paid=0,total=0,funded=None)
                if loan['state'] in ['Accepted','Active','Completed']:
                    loan['state']='Closed'
        loans.append(loan)
    lids = {r['id'] for r in loans}
    for row in records:
        if admin or (not row['loan'] and row['actor']==uid) or row['loan'] in lids:
            if lender and row['actor']!=uid:
                if row['event'] not in ['Application submitted','Risk assessed','Sent for review','Offer accepted',
                                         'Repayment received','Repaid in full','Request closed']:
                    continue
                row['payload']='{}'
            blocks.append(row)
    docs = [d for d in book.all('SELECT * FROM documents ORDER BY id DESC') if visible_doc(book,user,d)]
    me = dict(user,profile=json.loads(user['profile']),proof=json.loads(user['proof']),verified=verified(book,user))
    return dict(me=me,loans=loans,blocks=blocks,docs=docs,model=book.model.meta,
                bank=book.finances(uid) if user['role']=='borrower' else None,
                users=book.all('SELECT id,name,role,category,status,email FROM users ORDER BY rowid DESC') if admin else [],
                products=book.all('SELECT * FROM products'),
                notices=book.all('SELECT * FROM notices WHERE uid=? ORDER BY id DESC',uid),
                verification=book.chain.verify(book.db))
