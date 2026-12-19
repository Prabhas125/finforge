import json
import re
import secrets
from werkzeug.security import generate_password_hash
import bank
import contract
import finance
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

    def user(self,uid):
        user=self.db.get('users',uid)
        return {k:v for k,v in user.items() if k!='password'} if user else None

    def notify(self,people,message):
        admins=[u['id'] for u in self.db.rows('users',role='admin')]
        for uid in sorted(set(people+admins)):
            self.db.add('notices',uid=uid,message=message,created=now(),seen=0,mail='queued')

    def event(self,actor,event,loan=None,**data):
        return self.chain.append(self.db,actor,event,loan,**data)

    def document(self,owner,loan,name,data,lender=None,actor=None):
        body = data if isinstance(data,str) else json.dumps(data,indent=2,ensure_ascii=False)
        cid = self.vault.put(body.encode())
        self.db.add('documents',loan=loan,owner=owner,lender=lender,name=name,cid=cid,created=now())
        self.event(actor or lender or owner,'Document stored',loan,cid=cid,name=name)
        self.notify([owner]+([lender] if lender else []),f'Document stored · {name} · {owner}')
        return cid

    def enroll(self,uid,pwd,role,profile,category=None,approved=False,proof_file=None,activated=True,password_hash=None):
        status = 'Pending' if (role=='lender' or profile.get('dual')) and not approved else 'Approved'
        proof = self.chain.credential(uid,role,profile)
        self.db.put('users',uid,dict(id=uid,password=password_hash or generate_password_hash(pwd),role=role,
                      name=profile['name'],email=profile['email'],category=category,status=status,
                      activated=activated,profile=canonical(profile),proof=canonical(proof)))
        self.event(uid,'Registered',role=role,credential=digest(proof),status=status,
                   category=category,activated=activated)
        self.document(uid,None,'Signed identity',dict(profile=profile,**proof))
        if proof_file:
            self.document(uid,None,'Demo identity attachment',attachment(proof_file))
        self.notify([uid],f'Registration successful · {uid} · {status}')
        return dict(id=uid,status=status)

    def registration(self,data):
        data=finance.normalize_registration_references(data)
        role,uid = data.get('role'),data.get('id')
        check(role in ['borrower','lender','both'] and isinstance(uid,str) and
              re.fullmatch('[a-z][a-z0-9_]{3,23}',uid),'Use a unique lowercase user ID, 4–24 characters.')
        check(not self.user(uid),'User ID already in use.',409)
        from otp import mailbox
        email,phone=data.get('email'),data.get('phone')
        check(mailbox(email),'Enter an email address.')
        check(isinstance(phone,str) and re.fullmatch(r'DEMO-555-[0-9]{4}|\+?[0-9]{7,15}',phone),'Use a fictional phone number or DEMO-555-1234.')
        mode=data.get('kind','Individual')
        typ=data.get('lender_type',mode)
        check((mode,typ) in (('Individual','Individual'),('Business','Business'),('Business','Bank')),
              'Select the correct account and lender type.')
        check(typ!='Bank' or role=='lender','Bank profiles can lend only.')
        account=finance.account_for_registration(self.db,data,typ)
        profile=dict(name=words(data.get('name'),70),email=email.lower(),mobile=phone,
                     identity=finance.demo_identifier(data.get('identity') or ('ID' if mode=='Individual' else 'ORG')+'-DEMO-'+digest(uid)[:16].upper(),'ID' if mode=='Individual' else 'ORG'),
                     occupation='Demo applicant' if mode=='Individual' else words(data.get('business_type') or 'Demo business',50),
                     kind=mode,modern=True,dual=role=='both',lender_type=typ,email_verified=True,
                     email_verification_transport=data.get('verification_transport','local'))
        category=('Business' if mode=='Business' else 'Personal') if role in ('both','lender') else None
        role='borrower' if role=='both' else role
        check(not any(u['email'].lower()==profile['email'].lower() for u in self.db.rows('users')),
              'That email address is already registered.',409)
        if data.get('attachment'):
            attachment(data['attachment'])
        return uid,role,profile,category,account

    def register(self,data):
        uid,role,profile,category,account=self.registration(data)
        result=self.enroll(uid,None,role,profile,category,proof_file=data.get('attachment'),
                           password_hash=data['password_hash'])
        if not self.db.get('bank_accounts',account['account_number']):
            self.db.put('bank_accounts',account['account_number'],account)
        self.db.get('users',uid).update(account_number=account['account_number'],bank_id=account['bank_id'])
        return result

    def verify_email_contact(self,user,address):
        """Reissue a signed legacy demo identity only after successful email OTP."""
        uid=user['id']
        address=address.lower()
        check(not any(u['id']!=uid and u['email'].lower()==address for u in self.db.rows('users')),
              'This email address is already registered.',409)
        profile=finance.profile(user)
        previous=digest(json.loads(user['proof']))
        profile.update(email=address,email_verified=True,email_verification_transport='brevo')
        proof=self.chain.credential(uid,user['role'],profile)
        user.update(email=address,profile=canonical(profile),proof=canonical(proof))
        self.event(uid,'Contact email verified',previousCredential=previous,credential=digest(proof))
        self.document(uid,None,'Updated signed identity',dict(profile=profile,**proof))

    def finances(self,uid):
        u=self.user(uid)
        p=json.loads(u['profile'])
        f = bank.lookup(p['bank']) if p.get('bank') else dict(existing=0,balance=0,credit=0,late=0,
            obligations=0,history=[],loans=[],transactions=[],balances=[0]*6)
        stored=finance.bank_values(self,u)
        if stored:
            f.update(existing=stored['previous_loans']-stored['repaid_loans'],balance=stored['current_balance'],
                     late=stored['missed'],obligations=stored['emi'],balances=[stored['average_balance']]*6,
                     history=['On time']*stored['on_time']+['Late']*stored['missed'],loans=[],transactions=[])
        for r in self.db.rows('loans',owner=uid):
            if r['state'] not in ('Active','Accepted'):
                continue
            f['existing']+=1
            f['obligations']+=round(r['total']/r['months'])
        return f

    def assess(self,uid,data):
        cat = data.get('category')
        check(cat in TYPES and self.db.get('products',cat)['enabled'],
              'This category is unavailable.')
        u=self.user(uid)
        amount,months=integer(data.get('amount'),10000),integer(data.get('months'),3,360)
        bank_row=finance.bank_values(self,u)
        check(bank_row,'No bank account is linked to this profile.')
        income=bank_row['income']
        report=finance.borrower_report(self,u,amount,months)
        f=self.finances(uid)
        f['credit']=report['score']
        report.update(label={'Medium':'Intermediate'}.get(report['risk'],report['risk']),
                      inputs=dict(category=cat,amount=amount,months=months,income=income,
                                  **{k:f[k] for k in ('existing','balance','credit','late','obligations')}))
        return report,f

    def apply(self,uid,data):
        import document_qr
        user=self.user(uid)
        upload=data.get('attachment')
        receipt=None
        if isinstance(upload,dict):
            check(set(upload)=={'pdf'},'Upload the original demo PDF.')
            extra=upload['pdf']
            receipt=document_qr.verify(self.chain,uid,finance.kind(user),extra)
        else:
            extra=attachment(upload) if upload is not None else None
        report,f = self.assess(uid,data)
        v = report['inputs']
        category = v['category']
        preference=integer(data.get('preferred_bps',1200),1,3600)
        recommendations=finance.matches(self,user,report,category,v['amount'],v['months'],preference)
        lenders=[item['id'] for item in recommendations]
        check(lenders,'No approved lender is available for that category.')
        job = words(data.get('employment'),80)
        check(data.get('ifsc')=='DEMO0000001','Use the sandbox IFSC.')
        loan=self.db.add('loans',owner=uid,category=category,amount=v['amount'],months=v['months'],
                         income=v['income'],employment=job,ifsc=data['ifsc'],risk=canonical(report),
                         created=now(),state='Review',chosen=None,paid=0,total=0,funded=None,
                         preferred_bps=preference)
        self.event(uid,'Application submitted',loan,category=category)
        self.event(uid,'Risk assessed',loan,model=report['version'],report=digest(report),risk=report['label'])
        finance.record(self,uid,'business' if finance.kind(user)=='Business' else 'borrower',report,loan)
        self.document(uid,loan,'Loan application',dict(**v,employment=job,ifsc=data['ifsc']))
        self.document(uid,loan,'Financial snapshot',f)
        self.document(uid,loan,'ML assessment',report)
        if receipt:
            cid=self.document(uid,loan,document_qr.DOCUMENT_NAME,extra)
            self.event(uid,'Demo QR proof verified',loan,cid=cid,**receipt)
        elif extra:
            self.document(uid,loan,'Business financial statement' if finance.kind(user)=='Business' else 'Supporting document',extra)
        for lender in lenders:
            self.db.add('routes',loan=loan,lender=lender)
        self.event(uid,'Sent for review',loan,lenders=lenders)
        self.notify([uid],f'Application #{loan} submitted · {report["label"]} risk assessment complete · sent to {len(lenders)} lenders')
        self.notify(lenders,f'New {category} application · #{loan} · risk report available')
        return dict(loan=loan,risk=report)

    def routed(self,loan,uid):
        return bool(self.db.rows('routes',loan=loan,lender=uid))

    def allowed(self,user,loan):
        return user['role']=='admin' or user['id']==loan['owner'] or self.routed(loan['id'],user['id'])

    def execute(self,user,lid,action,data):
        loan = self.db.get('loans',lid)
        check(loan and self.allowed(user,loan),'Loan access denied.',403)
        uid,owner = user['id'],loan['owner']
        can_lend=uid!=owner and finance.lender(user) and self.routed(lid,uid)
        can_borrow=uid==owner and finance.borrower(user)
        check((can_lend and action in ('offer','decline','disburse')) or
              (can_borrow and action in ('accept','reject','repay')),'Role access denied.',403)
        offers = self.db.rows('offers',loan=lid)
        reason,info = '',{}
        recipients = [owner,uid]
        if action in ('offer','decline'):
            contract.review(loan,any(o['lender']==uid for o in offers))
            reason = words(data.get('reason'))
            rate = integer(data.get('bps'),1,3600) if action=='offer' else None
            terms = words(data.get('terms')) if rate else ''
            state = 'Offered' if rate else 'Declined'
            oid = self.db.add('offers',loan=lid,lender=uid,state=state,reason=reason,
                              rate=rate,terms=terms,created=now())
            info = dict(offer=oid,bps=rate,reason=reason,terms=terms)
            event = 'Approved and offered' if rate else 'Lender declined'
            if rate:
                contract.require(finance.lending_available(self,user)[2]>=loan['amount'],'Insufficient simulated lending capital.')
                risk=self.suitability(loan,user,rate)
                self.db.get('offers',oid)['assessment']=risk
                finance.record(self,uid,'lender',risk['lender'],lid)
                finance.record(self,owner,'transaction',risk,lid)
            self.document(owner,lid,'Rate proposal' if rate else 'Decision record',dict(lender=uid,**info),uid)
        elif action in ('accept','reject'):
            oid = integer(data.get('offer'))
            offer = next((o for o in offers if o['id']==oid),None)
            check(offer,'Unknown offer.')
            contract.choose(loan,offer)
            recipients.append(offer['lender'])
            accepted = action=='accept'
            if accepted:
                selected=self.user(offer['lender'])
                contract.require(selected['status']=='Approved' and finance.lending_available(self,selected)[2]>=loan['amount'],
                                 'The selected lender has insufficient simulated capital or is unavailable.')
                risk=self.suitability(loan,selected,offer['rate'])
                offer['assessment']=risk
                finance.record(self,owner,'transaction',risk,lid)
                total = contract.quote(loan['amount'],loan['months'],offer['rate'])
                loan.update(state='Accepted',chosen=oid,total=total)
                for prior in offers:
                    if prior['state']=='Offered':
                        prior['state']='Closed'
                others=[r['lender'] for r in self.db.rows('routes',loan=lid) if r['lender']!=offer['lender']]
                self.notify(others,f'Review closed · #{lid} · another offer selected')
            offer['state']='Accepted' if accepted else 'Rejected'
            info = dict(offer=oid,lender=offer['lender'])
            event = 'Offer accepted' if accepted else 'Offer rejected'
        else:
            chosen = next((o for o in offers if o['id']==loan['chosen']),None)
            if action=='disburse':
                contract.release(loan,chosen,uid)
                contract.require(not data.get('testOnly'),'Simulation only. A test cannot release funds.')
                check(self.user(uid)['status']=='Approved','Lender inactive.',403)
                amount = loan['amount']
                contract.require(finance.lending_available(self,user,exclude=lid)[2]>=amount,
                                 'Insufficient simulated lending capital.')
                loan.update(state='Active',funded=now())
                event = 'Disbursed'
                self.document(owner,lid,'Loan agreement',dict(simulation=True,loan=lid,borrower=owner,
                              principal=amount,months=loan['months'],total=loan['total'],offer=chosen,
                              monthlyEstimate=round(loan['total']/loan['months'],2),date=now()),uid)
            else:
                amount = integer(data.get('amount'),0,200000000)
                contract.require(data.get('expectedPaid',loan['paid'])==loan['paid'],
                                 'The balance has changed. Refresh before paying.')
                state = contract.repay(loan,amount)
                loan.update(state=state,paid=loan['paid']+amount)
                event = 'Repaid in full' if state=='Completed' else 'Repayment received'
            recipients.append(chosen['lender'])
            info = dict(reference='SIM-'+secrets.token_hex(8),amount=amount,kind=action,loanId=lid)
            self.db.add('transfers',loan=lid,kind=action,amount=amount,created=now(),reference=info['reference'])
            self.document(owner,lid,'Disbursement receipt' if action=='disburse' else 'Repayment receipt',
                          info,chosen['lender'],actor=uid)
            current = self.db.get('loans',lid)
            if current['state']=='Active':
                due = contract.schedule(current)
                self.notify([owner],f'Repayment reminder · #{lid} · INR {due["due"]:,} due {due["nextDate"]}')
        # Financial values and decision text live in protected records. The ledger carries a reference.
        self.event(uid,event,lid,recordHash=digest(info))
        self.notify(recipients,f'{event} · application #{lid} · {uid}')
        if action in ['decline','reject']:
            decisions=self.db.rows('offers',loan=lid)
            if (len(decisions)==len(self.db.rows('routes',loan=lid)) and
                    all(o['state'] in ('Rejected','Declined') for o in decisions)):
                loan['state']='Rejected'
                self.event(uid,'Request closed',lid)
                self.notify([owner],f'Application rejected · #{lid} · no open offers')
        return dict(message=event)

    def suitability(self,loan,offerer,bps):
        report=json.loads(loan['risk'])
        if 'score' not in report:
            report=finance.borrower_report(self,self.user(loan['owner']),loan['amount'],loan['months'])
        return finance.transaction_report(self,report,offerer,loan['amount'],loan['months'],bps,
                                          loan.get('preferred_bps',1200))
