import json
import re
import secrets
from werkzeug.security import generate_password_hash
import bank
import contract
from ledger import canonical, digest, now
from risk import TYPES


class Problem(Exception):
    def __init__(self,message,status=400):
        super().__init__(message)
        self.status = status


def check(test,message='Invalid input.',status=400):
    if not test:
        raise Problem(message,status)


def integer(value,low=1,high=20000000):
    check(type(value) is int and low<=value<=high,f'Enter a whole number from {low:,} to {high:,}.')
    return value


def words(value,limit=180):
    check(isinstance(value,str) and 2<=len(value.strip())<=limit and
          not re.search(r'[<>\x00-\x1f]|\d{7}',value),'Use short demo text without personal details.')
    return value.strip()


def attachment(data):
    check(isinstance(data,str) and data.startswith('DEMO:') and len(data)<=32000 and
          not re.search(r'\d{7}|@|[<>\x00]',data),
          'Attach a synthetic text file starting with DEMO: (up to 32,000 characters, no IDs or emails).')
    return data


class Book:
    def __init__(self,db,chain,vault,model):
        self.db,self.chain,self.vault,self.model = db,chain,vault,model

    def all(self,sql,*args):
        return [dict(r) for r in self.db.execute(sql,args)]

    def one(self,sql,*args):
        row = self.db.execute(sql,args).fetchone()
        return dict(row) if row else None

    def user(self,uid):
        return self.one('SELECT id,name,email,role,status,category,profile,proof FROM users WHERE id=?',uid)

    def notify(self,people,message):
        admins = [u['id'] for u in self.all("SELECT id FROM users WHERE role='admin'")]
        self.db.executemany('INSERT INTO notices(uid,message,created) VALUES(?,?,?)',
                            [(u,message,now()) for u in set(people+admins)])

    def event(self,actor,event,loan=None,**data):
        return self.chain.append(self.db,actor,event,loan,**data)

    def document(self,owner,loan,name,data,lender=None,actor=None):
        body = data if isinstance(data,str) else json.dumps(data,indent=2,ensure_ascii=False)
        cid = self.vault.put(body.encode())
        self.db.execute('INSERT INTO documents(loan,owner,lender,name,cid,created) VALUES(?,?,?,?,?,?)',
                        (loan,owner,lender,name,cid,now()))
        self.event(actor or lender or owner,'Document stored',loan,cid=cid,name=name)
        self.notify([owner]+([lender] if lender else []),f'Document stored · {name} · {owner}')
        return cid

    def enroll(self,uid,pwd,role,profile,category=None,approved=False,proof_file=None):
        status = 'Pending' if role=='lender' and not approved else 'Approved'
        proof = self.chain.credential(uid,role,profile)
        self.db.execute('INSERT INTO users VALUES(?,?,?,?,?,?,?,?,?)',
                        (uid,generate_password_hash(pwd),role,profile['name'],profile['email'],
                         category,status,canonical(profile),canonical(proof)))
        self.event(uid,'Registered',role=role,credential=digest(proof),status=status,category=category)
        self.document(uid,None,'Signed identity',dict(profile=profile,**proof))
        if proof_file:
            self.document(uid,None,'Demo identity attachment',attachment(proof_file))
        self.notify([uid],f'Registration successful · {uid} · {status}')
        return dict(id=uid,status=status)

    def register(self,data):
        role,uid = data.get('role'),data.get('id')
        check(role in ['borrower','lender'] and isinstance(uid,str) and
              re.fullmatch('[a-z][a-z0-9_]{3,23}',uid),'Use a unique lowercase user ID, 4–24 characters.')
        check(not self.user(uid),'User ID already in use.',409)
        category = None
        if role=='borrower':
            n = integer(data.get('sample'),1,300)
            profile = bank.identity(n)
            check(data.get('profile')==profile,'Select an unmodified demo identity.')
        else:
            category = data.get('category')
            check(category in TYPES)
            profile = dict(name=words(data.get('name'),50),email=uid+'@lender.test',category=category)
        check(not self.one('SELECT id FROM users WHERE email=?',profile['email']),'Demo identity already registered.',409)
        pwd = 'Demo!'+secrets.token_urlsafe(10)
        return dict(**self.enroll(uid,pwd,role,profile,category,proof_file=data.get('attachment')),password=pwd)

    def finances(self,uid):
        f = bank.lookup(json.loads(self.user(uid)['profile'])['bank'])
        for r in self.all("SELECT * FROM loans WHERE owner=? AND state IN ('Accepted','Active')",uid):
            f['existing']+=1
            f['obligations']+=round(r['total']/r['months'])
        return f

    def assess(self,uid,data):
        cat = data.get('category')
        check(cat in TYPES and self.one('SELECT enabled FROM products WHERE category=?',cat)['enabled'],
              'This category is unavailable.')
        f = self.finances(uid)
        inputs = dict(category=cat,amount=integer(data.get('amount'),10000),
                      months=integer(data.get('months'),3,360),income=integer(data.get('income'),5000,1000000),**f)
        return self.model.predict(inputs),f

    def apply(self,uid,data):
        report,f = self.assess(uid,data)
        v = report['inputs']
        category = v['category']
        lenders = [u['id'] for u in self.all("SELECT id FROM users WHERE role='lender' AND category=? AND status='Approved'",category)]
        check(lenders,'No approved lender is available for that category.')
        job = words(data.get('employment'),80)
        check(data.get('ifsc')=='DEMO0000001','Use the sandbox IFSC.')
        extra = attachment(data['attachment']) if data.get('attachment') else None
        loan = self.db.execute("""INSERT INTO loans(owner,category,amount,months,income,employment,ifsc,risk,created,state)
                              VALUES(?,?,?,?,?,?,?,?,?,'Review')""",
                              (uid,category,v['amount'],v['months'],v['income'],job,data['ifsc'],canonical(report),now())).lastrowid
        self.event(uid,'Application submitted',loan,category=category,amount=v['amount'],months=v['months'])
        self.event(uid,'Risk assessed',loan,model=report['version'],report=digest(report),risk=report['label'])
        self.document(uid,loan,'Loan application',dict(**v,employment=job,ifsc=data['ifsc']))
        self.document(uid,loan,'Financial snapshot',f)
        self.document(uid,loan,'ML assessment',report)
        if extra:
            self.document(uid,loan,'Supporting document',extra)
        self.db.executemany('INSERT INTO routes VALUES(?,?)',[(loan,l) for l in lenders])
        self.event(uid,'Sent for review',loan,lenders=lenders)
        self.notify([uid],f'Application #{loan} submitted · {report["label"]} risk assessment complete · sent to {len(lenders)} lenders')
        self.notify(lenders,f'New {category} application · #{loan} · risk report available')
        return dict(loan=loan,risk=report)

    def routed(self,loan,uid):
        return self.one('SELECT 1 FROM routes WHERE loan=? AND lender=?',loan,uid)

    def allowed(self,user,loan):
        return user['role']=='admin' or user['id']==loan['owner'] or self.routed(loan['id'],user['id'])

    def execute(self,user,lid,action,data):
        loan = self.one('SELECT * FROM loans WHERE id=?',lid)
        check(loan and self.allowed(user,loan),'Loan access denied.',403)
        uid,owner = user['id'],loan['owner']
        check(action in (['offer','decline','disburse'] if user['role']=='lender' else
                         ['accept','reject','repay'] if user['role']=='borrower' else []),'Role access denied.',403)
        offers = self.all('SELECT * FROM offers WHERE loan=?',lid)
        reason,info = '',{}
        recipients = [owner,uid]
        if action in ('offer','decline'):
            contract.review(loan,any(o['lender']==uid for o in offers))
            reason = words(data.get('reason'))
            rate = integer(data.get('bps'),1,3600) if action=='offer' else None
            terms = words(data.get('terms')) if rate else ''
            state = 'Offered' if rate else 'Declined'
            oid = self.db.execute('INSERT INTO offers(loan,lender,state,reason,rate,terms,created) VALUES(?,?,?,?,?,?,?)',
                                  (lid,uid,state,reason,rate,terms,now())).lastrowid
            info = dict(offer=oid,bps=rate,reason=reason,terms=terms)
            event = 'Approved and offered' if rate else 'Lender declined'
            self.document(owner,lid,'Rate proposal' if rate else 'Decision record',dict(lender=uid,**info),uid)
        elif action in ('accept','reject'):
            oid = integer(data.get('offer'))
            offer = next((o for o in offers if o['id']==oid),None)
            check(offer,'Unknown offer.')
            contract.choose(loan,offer)
            recipients.append(offer['lender'])
            accepted = action=='accept'
            if accepted:
                total = contract.quote(loan['amount'],loan['months'],offer['rate'])
                self.db.execute("UPDATE loans SET state='Accepted',chosen=?,total=? WHERE id=?",(oid,total,lid))
                self.db.execute("UPDATE offers SET state='Closed' WHERE loan=? AND state='Offered'",(lid,))
                others = [r['lender'] for r in self.all('SELECT lender FROM routes WHERE loan=?',lid) if r['lender']!=offer['lender']]
                self.notify(others,f'Review closed · #{lid} · another offer selected')
            self.db.execute('UPDATE offers SET state=? WHERE id=?',('Accepted' if accepted else 'Rejected',oid))
            info = dict(offer=oid,lender=offer['lender'])
            event = 'Offer accepted' if accepted else 'Offer rejected'
        else:
            chosen = next((o for o in offers if o['id']==loan['chosen']),None)
            if action=='disburse':
                contract.release(loan,chosen,uid)
                contract.require(not data.get('testOnly'),'Simulation only. A test cannot release funds.')
                check(self.user(uid)['status']=='Approved','Lender inactive.',403)
                amount = loan['amount']
                self.db.execute("UPDATE loans SET state='Active',funded=? WHERE id=?",(now(),lid))
                event = 'Disbursed'
                self.document(owner,lid,'Loan agreement',dict(simulation=True,loan=lid,borrower=owner,
                              principal=amount,months=loan['months'],total=loan['total'],offer=chosen,
                              monthlyEstimate=round(loan['total']/loan['months'],2),date=now()),uid)
            else:
                amount = integer(data.get('amount'),0,200000000)
                contract.require(data.get('expectedPaid',loan['paid'])==loan['paid'],
                                 'The balance has changed. Refresh before paying.')
                state = contract.repay(loan,amount)
                self.db.execute('UPDATE loans SET state=?,paid=paid+? WHERE id=?',(state,amount,lid))
                event = 'Repaid in full' if state=='Completed' else 'Repayment received'
            recipients.append(chosen['lender'])
            info = dict(reference='SIM-'+secrets.token_hex(8),amount=amount,kind=action,loanId=lid)
            self.db.execute('INSERT INTO transfers(loan,kind,amount,created,reference) VALUES(?,?,?,?,?)',
                            (lid,action,amount,now(),info['reference']))
            self.document(owner,lid,'Disbursement receipt' if action=='disburse' else 'Repayment receipt',
                          info,chosen['lender'],actor=uid)
            current = self.one('SELECT * FROM loans WHERE id=?',lid)
            if current['state']=='Active':
                due = contract.schedule(current)
                self.notify([owner],f'Repayment reminder · #{lid} · INR {due["due"]:,} due {due["nextDate"]}')
        self.event(uid,event,lid,**info)
        self.notify(recipients,f'{event} · application #{lid} · {uid}')
        if action in ['decline','reject']:
            open_count = self.one("""SELECT count(*) n FROM routes r LEFT JOIN offers o
                       ON o.loan=r.loan AND o.lender=r.lender WHERE r.loan=? AND
                       (o.id IS NULL OR o.state='Offered')""",lid)['n']
            if not open_count:
                self.db.execute("UPDATE loans SET state='Rejected' WHERE id=?",(lid,))
                self.event(uid,'Request closed',lid)
                self.notify([owner],f'Application rejected · #{lid} · no open offers')
        return dict(message=event)
