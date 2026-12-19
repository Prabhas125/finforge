import hashlib
import secrets
import threading
import time
from pathlib import Path
from flask import Flask,request,g,jsonify
from werkzeug.security import check_password_hash,generate_password_hash
from werkzeug.exceptions import HTTPException

from bank import identity
from contract import Reverted
from database import Store,config,location,Unavailable,Conflict
from ledger import Chain,secret,digest
from network import Vault,Mail
from otp import Codes,mail_settings
from risk import RiskModel,TYPES
from seed import provision
from service import Book,Problem,check,integer
from views import dashboard,verified,visible_doc
import finance
import document_qr
import messaging
from demo_roster import load_invites,binding as invite_binding
from assistant_chat import Assistant, context, emi, extract_emi, sanitize


def create_app(directory=None,settings=None):
    env=config() if settings is None else settings
    root=Path(directory or location(env))
    root.mkdir(parents=True,exist_ok=True)
    app=Flask(__name__,static_folder='web',static_url_path='/web')
    app.config.update(MAX_CONTENT_LENGTH=160000,TRUSTED_HOSTS=['localhost','127.0.0.1'])
    store=Store(root,env)
    db=store.begin()
    if not db.empty and not all((root/k).exists() for k in ('issuer.key','vault.key','head.json','otp.key')):
        raise Unavailable('Existing database requires its original runtime keys, signed head and storage nodes.')
    chain,model=Chain(root),RiskModel()
    if not db.empty and not chain.verify(db)['ok']:
        raise Unavailable('The database does not match this installation. Restore its original state.')
    if db.empty and chain.anchor.exists():
        raise Unavailable('Missing database for existing signed head. Restore the associated database.')
    mail=Mail(root)
    codes=Codes(root,env,mail)
    invites=load_invites(root)
    loaded_mail=mail_settings(env)

    def mail_config_current():
        # Explicitly injected test installations never consult host settings.
        if directory is not None:
            return True
        try:
            return loaded_mail==mail_settings(config()) and invites==load_invites(root)
        except (OSError,ValueError):
            return False
    assistant=Assistant(env)
    vault=Vault(root,secret(root/'vault.key'))
    if db.empty:
        provision(Book(db,chain,vault,model),root)
        db.commit()
        chain.checkpoint(db)
    lock=store.lock
    dummy=generate_password_hash(secrets.token_urlsafe(12))
    wake,stop=threading.Event(),threading.Event()
    app.extensions.update(vault=vault,mail=mail,chain=chain,store=store,codes=codes,
                          root=root,stop=stop,wake=wake)

    def deliver():
        # OTP and private message alerts use the configured relay. Loan lifecycle
        # details stay in the local test inbox.
        while not stop.is_set():
            if not wake.wait(3):
                continue
            wake.clear()
            try:
                # Do not send queued email using superseded credentials/routes.
                if not mail_config_current():
                    continue
                with lock:
                    snapshot=store.begin()
                    if not chain.verify(snapshot)['ok']:
                        continue
                    queue=snapshot.rows('notices',mail='queued')[:500]
                if messaging.drain_notifications(store,codes,stop):
                    wake.set()
                if not queue:
                    continue
                statuses={}
                for item in queue:
                    if stop.is_set():
                        return
                    try:
                        mail.send(snapshot.get('users',item['uid'])['email'],item['message'])
                        statuses[item['id']]='delivered'
                    except OSError:
                        statuses[item['id']]='failed'
                with lock:
                    snapshot=store.begin()
                    for key,value in statuses.items():
                        snapshot.get('notices',key)['mail']=value
                    snapshot.commit()
                if len(queue)==500:
                    wake.set()
            except (Conflict,Unavailable):
                if not stop.wait(5):
                    wake.set()

    worker=threading.Thread(target=deliver,daemon=True)
    app.extensions['worker']=worker
    worker.start()
    wake.set()

    @app.before_request
    def before():
        if request.endpoint=='health':
            return
        if not request.path.startswith('/api/'):
            return
        write = request.method=='POST'
        if write:
            check(request.is_json and request.headers.get('X-Lendwell')=='demo','JSON requests only.',403)
            check(request.headers.get('Origin',request.host_url.rstrip('/'))==request.host_url.rstrip('/'),'Invalid origin.',403)
            g.data=request.get_json()
            check(isinstance(g.data,dict))
        # Public help never loads the database or any authenticated account context.
        if request.endpoint in ('chat_support','clear_support'):
            return
        if request.path in ('/api/login','/api/register','/api/otp/verify','/api/otp/resend'):
            check(mail_config_current(),'Email configuration changed. Restart the Lendwell server before requesting a new code.',503)
        lock.acquire()
        g.locked=True
        g.db=db=store.begin()
        if not db.empty:
            db.delete('challenges',lambda ch:ch['expires']<=time.time())
        g.book=b=Book(db,chain,vault,model)
        g.start=len(db.data['blocks'])
        if not db.rows('users'):
            raise Unavailable('The configured database is missing.')
        if write and request.path!='/api/verify':
            check(chain.verify(db)['ok'],'Integrity check failed. Writes are locked.',409)
        if request.path in ['/api/register','/api/login','/api/samples','/api/bank-id','/api/otp/verify','/api/otp/resend']:
            return
        g.token=hashlib.sha256(request.cookies.get('lw','').encode()).hexdigest()
        session=db.get('sessions',g.token)
        check(session and session['expires']>time.time(),'Please log in again.',401)
        g.user=b.user(session['uid'])
        check(g.user and g.user['activated'] and g.user['status']=='Approved' and verified(b,g.user),
              'Account unavailable.',403)
        if codes.mode=='brevo' and env.get('OTP_BIND_'+g.user['id'].upper())=='1':
            dest=codes.address(g.user['id'],g.user['email'],'login',bool(finance.profile(g.user).get('email_verified')))
            check(secrets.compare_digest(session.get('otp_destination',''),codes.mac('session-contact',codes.mode,dest.lower())),
                  'Sign in again to verify the configured demo email.',401)
        g.csrf=session['csrf']
        if write:
            check(secrets.compare_digest(request.headers.get('X-CSRF',''),g.csrf),'Invalid session token.',403)

    @app.after_request
    def finish(response):
        if 'db' in g and not g.get('read_only') and request.method=='POST' and (response.status_code<400 or g.get('persist_error')):
            try:
                g.db.commit()
                if g.start!=len(g.db.data['blocks']):
                    chain.checkpoint(g.db)
                    wake.set()
                if g.get('chat_wake'):
                    wake.set()
            except Conflict:
                response=jsonify(error='Data changed during this request. Refresh and try again.')
                response.status_code=409
            except (Unavailable,OSError):
                response=jsonify(error='Storage confirmation failed. Check the database before retrying.')
                response.status_code=503
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
            'X-Frame-Options':'DENY','Referrer-Policy':'no-referrer',
            'Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.teardown_request
    def close(error):
        if g.get('locked'):
            lock.release()

    @app.errorhandler(Problem)
    @app.errorhandler(HTTPException)
    def error(exc):
        return jsonify(error=str(exc)),exc.status if isinstance(exc,Problem) else exc.code

    @app.errorhandler(OSError)
    def storage_error(exc):
        return jsonify(error='Storage unavailable or content verification failed.'),503

    @app.get('/')
    def index():
        return app.send_static_file('index.html')

    @app.get('/api/health')
    def health():
        # A readiness check must be safe to call before sign-in. Never send an OTP here.
        try:
            with lock:
                snapshot=store.begin()
                ready=bool(snapshot.rows('users')) and chain.verify(snapshot)['ok']
        except (Unavailable,Conflict,OSError):
            ready=False
        return jsonify(service='lendwell',ready=ready,mailConfigCurrent=mail_config_current()),200 if ready else 503

    @app.errorhandler(Unavailable)
    @app.errorhandler(Conflict)
    def db_error(exc):
        return jsonify(error='Database conflict or connection failure. Please refresh.'),409 if isinstance(exc,Conflict) else 503

    @app.get('/api/samples')
    def samples_api():
        taken={finance.profile(u).get('bank') for u in g.db.rows('users')}
        return jsonify([dict(sample=i,profile=identity(i)) for i in range(3,301)
                        if identity(i)['bank'] not in taken][:12])

    @app.get('/api/bank-id')
    def assigned_bank():
        number=finance.demo_identifier(request.args.get('account_number'),'ACCT')
        row=g.db.get('bank_accounts',number)
        check(row,'Unknown synthetic account number.',404)
        return dict(bank_id=row['bank_id'])

    def throttle(bucket,limit):
        now=int(time.time())
        g.db.delete('attempts',lambda a:a['stamp']<now-600)
        count=sum(a['stamp']>now-300 for a in g.db.rows('attempts',bucket=bucket))
        check(count<limit,'Too many attempts. Try again in five minutes.',429)
        g.db.add('attempts',bucket=bucket,stamp=now)

    def reserved_enrollment(uid,email):
        email=email.lower() if isinstance(email,str) else ''
        if any((uid==key or email==invite['email'].lower()) and not g.db.get('users',key) for key,invite in invites.items()):
            return True
        return any(email and key.startswith('OTP_BIND_') and value=='1' and
                   str(env.get('OTP_TO_'+key[9:],'')).lower()==email for key,value in env.items())

    def registration_challenge(data,password_hash,invitation=None):
        data=finance.normalize_registration_references(data)
        uid,_,profile,_,account=g.book.registration(data)
        pending=dict(id=uid,role=data['role'],kind=profile['kind'],name=profile['name'],
                     email=profile['email'],phone=profile['mobile'],identity=profile['identity'],
                     lender_type=profile['lender_type'],business_type=profile['occupation'],
                     account_number=account['account_number'] if data.get('account_number') else '',
                     bank_id=account['bank_id'],
                     verification_transport=codes.mode,
                     password_hash=password_hash)
        if data.get('attachment'):
            pending['attachment']=data['attachment']
        if invitation:
            pending['invitation']=invite_binding(invitation)
        g.persist_error=True  # persist rate limits even when the relay is unavailable
        return codes.issue(g.db,uid,profile['email'],'register',pending,
                           request.headers.get('X-Lendwell-Language'),ip=request.remote_addr),202

    @app.post('/api/register')
    def register():
        g.persist_error=True
        throttle('register-ip:'+digest(request.remote_addr or 'unknown'),20)
        throttle('register',25)
        check(not reserved_enrollment(g.data.get('id'),g.data.get('email')),
              'This demo account has an invitation or assigned login. Use Log in with its supplied credentials.',409)
        password=g.data.get('password')
        check(isinstance(password,str) and 10<=len(password)<=100,'Use a demo password of 10-100 characters.')
        return registration_challenge(g.data,generate_password_hash(password))

    @app.post('/api/login')
    def login():
        uid,pwd=g.data.get('id'),g.data.get('password')
        check(isinstance(uid,str) and isinstance(pwd,str) and len(uid)<=24 and len(pwd)<=100)
        bucket='login:'+digest(uid)
        throttle(bucket,7)
        throttle('all-logins',100)
        row=g.db.get('users',uid)
        invite=invites.get(uid) if not row else None
        target_hash=row['password'] if row else invite['password_hash'] if invite else dummy
        if not check_password_hash(target_hash,pwd) or not (row or invite):
            g.persist_error=True
            g.book.event('system','Login failed',subjectHash=digest(uid))
            raise Problem('Incorrect demo ID or password.',401)
        if invite:
            return registration_challenge(invite,target_hash,invite)
        check(row['status']=='Approved','Account '+row['status'].lower()+'. Contact the administrator.',403)
        check(verified(g.book,row),'Identity verification failed.',403)
        purpose='login' if row['activated'] else 'activate'
        g.persist_error=True
        return codes.issue(g.db,uid,row['email'],purpose,dict(binding=digest(row['password'])),
                           request.headers.get('X-Lendwell-Language'),
                           verified=bool(finance.profile(row).get('email_verified') or finance.profile(row).get('modern')),ip=request.remote_addr),202

    def challenge():
        key,ch=codes.lookup(g.db,g.data.get('challenge'))
        uid=ch['uid']
        data=codes.details(ch)
        if ch['purpose']=='register':
            if data.get('invitation'):
                invite=invites.get(uid)
                check(invite and secrets.compare_digest(data['invitation'],invite_binding(invite)),
                      'Invitation changed. Sign in again.',403)
            else:
                check(not reserved_enrollment(uid,data.get('email')),'This demo account has an assigned login. Start again.',409)
            expected,_,profile,_,_=g.book.registration(data)
            check(expected==uid,'Invalid enrollment.',403)
            alias=profile['email']
            email_verified=False
        else:
            user=g.db.get('users',uid)
            check(user and user['status']=='Approved' and verified(g.book,user)
                  and data['binding']==digest(user['password'])
                  and user['activated']==(ch['purpose']=='login'),'Account changed. Sign in again.',403)
            alias=user['email']
            email_verified=bool(finance.profile(user).get('email_verified') or finance.profile(user).get('modern'))
        address=codes.address(uid,alias,ch['purpose'],email_verified)
        check(secrets.compare_digest(ch['destination'],codes.mac(codes.mode,address)),
              'The email route changed. Start again to request a new code.',410)
        return key,ch,data,alias,email_verified

    @app.post('/api/otp/resend')
    def resend():
        key,ch,data,alias,email_verified=challenge()
        g.persist_error=True
        return codes.issue(g.db,ch['uid'],alias,ch['purpose'],data,
                           request.headers.get('X-Lendwell-Language'),verified=email_verified,ip=request.remote_addr),202

    @app.post('/api/otp/verify')
    def verify_code():
        try:
            throttle('otp-verify-ip:'+digest(request.remote_addr or 'unknown'),100)
            key,ch,data,alias,email_verified=challenge()
        except Problem:
            g.persist_error=True
            raise
        uid=ch['uid']
        if not codes.matches(key,ch,g.data.get('code'),codes.address(uid,alias,ch['purpose'],email_verified)):
            ch['attempts']+=1
            g.persist_error=True
            g.book.event('system','OTP verification failed',subjectHash=digest(uid),purpose=ch['purpose'])
            raise Problem('Incorrect code. Five unsuccessful attempts invalidate the code.',401)
        g.db.delete('challenges',lambda item:item['uid']==uid)
        if ch['purpose']=='register':
            result=g.book.register(data)
            g.book.event(uid,'Registration OTP verified')
            return result,201
        row=g.db.get('users',uid)
        if codes.mode=='brevo' and env.get('OTP_BIND_'+uid.upper())=='1' and not email_verified:
            address=codes.address(uid,alias,ch['purpose'],email_verified)
            g.book.verify_email_contact(row,address)
        if ch['purpose']=='activate':
            row['activated']=True
            g.book.event(uid,'Account activated')
            g.book.notify([uid],f'Registration verified · {uid}')
        g.db.delete('attempts',lambda a:a['bucket']=='login:'+digest(uid))
        old_session=hashlib.sha256(request.cookies.get('lw','').encode()).hexdigest()
        g.db.delete('sessions',lambda s:s['expires']<=time.time() or s['key']==old_session)
        token=secrets.token_urlsafe(32)
        csrf=secrets.token_urlsafe(24)
        key=hashlib.sha256(token.encode()).hexdigest()
        address=codes.address(uid,row['email'],'login',bool(finance.profile(row).get('email_verified') or finance.profile(row).get('modern')))
        g.db.put('sessions',key,dict(key=key,uid=uid,expires=int(time.time())+7200,csrf=csrf,
                                     otp_destination=codes.mac('session-contact',codes.mode,address.lower())))
        g.book.event(uid,'Signed in',method='password + email OTP',purpose=ch['purpose'])
        g.book.notify([uid],f'Login successful · {uid} · {row["role"]}')
        response=jsonify(role=row['role'],csrf=csrf)
        response.set_cookie('lw',token,max_age=7200,httponly=True,samesite='Strict',secure=request.is_secure)
        return response

    @app.post('/api/logout')
    def logout():
        g.db.delete('sessions',lambda s:s['key']==g.token)
        assistant.clear(g.token)
        g.book.event(g.user['id'],'Signed out')
        response=jsonify(ok=True)
        response.delete_cookie('lw')
        return response

    @app.get('/api/dashboard')
    def overview():
        return dict(csrf=g.csrf,database=store.backend.label,otpTransport=codes.mode,
                    unreadMessages=messaging.unread(g.db,g.user['id']),**dashboard(g.book,g.user))

    @app.post('/api/chatbot/message')
    def chat_message():
        raw=g.data.get('message')
        check(isinstance(raw,str) and 0<len(raw.strip())<=1400,'Enter a question of up to 1,400 characters.')
        supplied=g.data.get('emi')
        check(supplied is None or isinstance(supplied,dict),'Invalid EMI values.')
        calculation=(emi(supplied.get('principal'),supplied.get('annual_bps'),supplied.get('months'))
                     if supplied is not None else extract_emi(raw))
        identity=finance.profile(g.user)
        secrets_for_user=[g.db.get('users',g.user['id'])['password'],assistant.api_key,
                          g.user['name'],g.user['email'],identity.get('identity'),identity.get('mobile')]
        stored=finance.bank_values(g.book,g.user)
        if stored:
            secrets_for_user.extend([stored['bank_id'],stored['account_number']])
        message=sanitize(raw.strip(),secrets_for_user)
        facts,display_matches=context(g.book,g.user,message)
        # Gemini receives only the allowlisted copy. It cannot hold the database request lock.
        g.read_only=True
        g.locked=False
        lock.release()
        return dict(assistant.answer(g.user['id'],g.token,message,facts,calculation),matches=display_matches)

    @app.post('/api/chatbot/clear')
    def clear_chat():
        g.read_only=True
        assistant.clear(g.token)
        return dict(success=True)

    @app.post('/api/chatbot/support')
    def chat_support():
        message=g.data.get('message')
        check(isinstance(message,str) and 0<len(message.strip())<=1400,'Enter a question of up to 1,400 characters.')
        cookie=request.cookies.get('lw_support','')
        if len(cookie)!=43 or not all(c.isascii() and (c.isalnum() or c in '-_') for c in cookie):
            cookie=secrets.token_urlsafe(32)
        token='guest:'+digest(cookie)
        bucket='guest:'+digest(request.remote_addr or 'local')
        reply=assistant.answer(bucket,token,sanitize(message.strip(),[assistant.api_key]),
                               {'support_only':True,'simulated':True},extract_emi(message))
        response=jsonify(reply)
        response.set_cookie('lw_support',cookie,max_age=1800,httponly=True,samesite='Strict',secure=request.is_secure)
        return response

    @app.post('/api/chatbot/support/clear')
    def clear_support():
        cookie=request.cookies.get('lw_support','')
        if len(cookie)==43:
            assistant.clear('guest:'+digest(cookie))
        response=jsonify(success=True)
        response.delete_cookie('lw_support')
        return response

    @app.post('/api/seen')
    def seen():
        for notice in g.db.rows('notices',uid=g.user['id']):
            notice['seen']=1
        return dict(ok=True)

    @app.post('/api/verify')
    def verify():
        return chain.verify(g.db,g.data.get('tamper') is True)

    @app.post('/api/export')
    def export():
        check(g.user['role']=='admin','Administrator only.',403)
        g.book.event(g.user['id'],'Audit export requested')
        rows=g.db.rows('blocks')
        head={k:rows[-1][k] for k in ('height','hash')}
        return dict(blocks=rows,head=head,signature=chain.sign(head),publicKey=chain.public.public_bytes_raw().hex())

    @app.post('/api/proofs/sample')
    def proof_sample():
        check(finance.borrower(g.user),'Borrowers only.',403)
        g.read_only=True
        pdf=document_qr.issue(chain,g.user['id'],finance.kind(g.user),g.data.get('altered') is True)
        return dict(pdf=pdf)

    @app.post('/api/proofs/verify')
    def proof_verify():
        check(finance.borrower(g.user),'Borrowers only.',403)
        g.read_only=True
        return document_qr.verify(chain,g.user['id'],finance.kind(g.user),g.data.get('pdf'))

    @app.post('/api/preview')
    @app.post('/api/apply')
    def apply():
        check(finance.borrower(g.user),'Borrowers only.',403)
        if request.path.endswith('preview'):
            return g.book.assess(g.user['id'],g.data)[0]
        return g.book.apply(g.user['id'],g.data),201

    @app.get('/api/finance/profile')
    def finance_profile():
        me=g.user
        check(me['role']!='admin','Account profiles are available to lending participants.',403)
        uid=me['id']
        return dict(bank=finance.bank_values(g.book,me),
                    kind=finance.kind(me),canBorrow=finance.borrower(me),canLend=finance.lender(me),
                    lender=g.db.get('lender_profiles',uid),lenderType=finance.lender_type(me),
                    lenderAssessment=finance.lender_report(g.book,me) if finance.lender(me) else None,
                    history=g.db.rows('assessments',uid=uid)[-20:][::-1])

    @app.post('/api/finance/bank')
    def save_finance_bank():
        raise Problem('Synthetic bank records are managed in the bank registry.',403)

    @app.post('/api/finance/lender')
    def save_finance_lender():
        check(finance.lender(g.user),'Lenders only.',403)
        row=finance.lender_record(g.data,g.user)
        finance.put_owned(g.db,'lender_profiles',g.user['id'],row)
        g.book.event(g.user['id'],'Synthetic lending profile updated')
        return dict(saved=True)

    @app.post('/api/assessments/borrower')
    @app.post('/api/assessments/business')
    @app.post('/api/matches')
    def assess_finance():
        check(finance.borrower(g.user),'Borrowers only.',403)
        business=finance.kind(g.user)=='Business'
        if request.path.endswith('/business'):
            check(business,'Business borrowers only.',403)
        report,_=g.book.assess(g.user['id'],g.data)
        if request.path=='/api/matches':
            v=report['inputs']
            result=finance.matches(g.book,g.user,report,v['category'],v['amount'],v['months'],
                                   integer(g.data.get('preferred_bps',1200),1,3600))
            return dict(matches=result[:20],risk=report)
        record=finance.record(g.book,g.user['id'],'business' if business else 'borrower',report)
        return dict(id=record,assessment=report)

    @app.post('/api/assessments/lender')
    def assess_lender():
        check(finance.lender(g.user),'Lenders only.',403)
        report=finance.lender_report(g.book,g.user)
        record=finance.record(g.book,g.user['id'],'lender',report)
        return dict(id=record,assessment=report)

    @app.post('/api/assessments/transaction')
    def assess_transaction():
        lid=integer(g.data.get('loan'))
        loan=g.db.get('loans',lid)
        oid=integer(g.data.get('offer'))
        offer=g.db.get('offers',oid)
        check(loan and offer and offer['loan']==lid and offer.get('rate') and
              g.user['id'] in (loan['owner'],offer['lender']),'Offer access denied.',403)
        result=g.book.suitability(loan,g.book.user(offer['lender']),offer['rate'])
        record=finance.record(g.book,g.user['id'],'transaction',result,lid)
        return dict(id=record,assessment=result)

    @app.post('/api/loans/<int:lid>/<action>')
    def execute(lid,action):
        try:
            return g.book.execute(g.user,lid,action,g.data)
        except Reverted as exc:
            g.db.rollback()
            g.book.event(g.user['id'],'Contract reverted',lid,action=action,reason=str(exc))
            g.book.notify([g.user['id']],f'Contract reverted · #{lid} · {exc}')
            g.persist_error=True
            return jsonify(error=str(exc),reverted=True),409

    @app.post('/api/documents/<int:doc_id>')
    def retrieve(doc_id):
        doc=g.db.get('documents',doc_id)
        check(doc and visible_doc(g.book,g.user,doc),'Document access denied.',403)
        data,replicas=vault.get(doc['cid'])
        if doc['name']==document_qr.DOCUMENT_NAME:
            encoded=data.decode('ascii')
            owner=g.book.user(doc['owner'])
            receipt=document_qr.verify(chain,owner['id'],finance.kind(owner),encoded)
            g.book.event(g.user['id'],'Document retrieved',doc['loan'],cid=doc['cid'],replicas=replicas)
            return dict(pdf=encoded,proof=receipt,cid=doc['cid'],replicas=replicas)
        g.book.event(g.user['id'],'Document retrieved',doc['loan'],cid=doc['cid'],replicas=replicas)
        return dict(text=data.decode(),cid=doc['cid'],replicas=replicas)

    @app.post('/api/admin')
    def manage():
        check(g.user['role']=='admin','Administrator only.',403)
        status=g.data.get('status')
        uid=g.data.get('id')
        cat=g.data.get('category')
        if cat in TYPES:
            check(status in ['Enabled','Paused'])
            g.db.get('products',cat)['enabled']=int(status=='Enabled')
            g.book.event(g.user['id'],'Product '+status.lower(),category=cat)
        else:
            check(isinstance(uid,str))
            target=g.db.get('users',uid)
            check(target and target['role']!='admin' and status in ['Approved','Rejected','Suspended'])
            if status!='Approved':
                for loan in g.db.rows('loans'):
                    if loan['state'] not in ('Review','Accepted','Active'):
                        continue
                    selected=g.db.get('offers',loan['chosen'])
                    check(loan['owner']!=uid and not (selected and selected['lender']==uid)
                          and not (loan['state']=='Review' and g.book.routed(loan['id'],uid)),
                          'Resolve open commitments first.',409)
                for collection in ('sessions','challenges'):
                    g.db.delete(collection,lambda r:r['uid']==uid)
            target['status']=status
            g.book.event(g.user['id'],'Account '+status.lower(),account=uid)
            g.book.notify([uid],f'Account {status.lower()} · {uid}')
        return dict(message=status)

    messaging.install(app,env,throttle)
    return app


if __name__=='__main__':
    from launch import serve
    serve(create_app,open_browser=False)
