import os
import secrets
import sqlite3
import threading
import time
import json
from pathlib import Path
from flask import Flask,request,g,jsonify,abort
from werkzeug.security import check_password_hash,generate_password_hash
from werkzeug.exceptions import HTTPException
from bank import identity
from contract import Reverted
from ledger import Chain,secret
from network import Vault,Mail
from risk import RiskModel,TYPES
from seed import seed
from service import Book,Problem,check
from views import dashboard,verified,visible_doc

BASE = Path(__file__).resolve().parent


def create_app(directory=None,samples=True):
    root = Path(directory or BASE/'runtime')
    root.mkdir(parents=True,exist_ok=True)
    app=Flask(__name__,static_folder='web',static_url_path='/web')
    app.config.update(MAX_CONTENT_LENGTH=160000,TRUSTED_HOSTS=['localhost','127.0.0.1'])
    chain,model = Chain(root),RiskModel()
    vault,mail = Vault(root,secret(root/'vault.key')),Mail(root)
    app.extensions.update(vault=vault,mail=mail,chain=chain)
    lock = threading.RLock()
    dummy = generate_password_hash(secrets.token_urlsafe(12))

    def connect():
        db = sqlite3.connect(root/'lendwell.db',timeout=12)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        return db

    db = connect()
    db.executescript((BASE/'schema.sql').read_text())
    if not db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
        if chain.anchor.exists():
            raise RuntimeError('Missing database for existing signed head.')
        with db:
            seed(Book(db,chain,vault,model),root,samples)
        chain.checkpoint(db)
    db.close()
    wake=threading.Event()
    stop=threading.Event()
    app.extensions['stop']=stop

    def deliver():
        while not stop.is_set():
            wake.wait(5)
            wake.clear()
            db=connect()
            try:
                queue=db.execute("""SELECT n.id,u.email,n.message FROM notices n JOIN users u ON n.uid=u.id
                                     WHERE n.mail='queued' ORDER BY n.id LIMIT 500""").fetchall()
                for item in queue:
                    if stop.is_set():
                        break
                    try:
                        mail.send(item['email'],item['message'])
                        status='delivered'
                    except OSError:
                        status='failed'
                    with db:
                        db.execute('UPDATE notices SET mail=? WHERE id=?',(status,item['id']))
            finally:
                db.close()
    worker=threading.Thread(target=deliver,daemon=True)
    app.extensions.update(worker=worker,wake=wake)
    worker.start()
    wake.set()

    @app.before_request
    def before():
        if not request.path.startswith('/api/'):
            return
        write = request.method=='POST'
        if write:
            check(request.is_json and request.headers.get('X-Lendwell')=='demo','JSON requests only.',403)
            check(request.headers.get('Origin',request.host_url.rstrip('/'))==request.host_url.rstrip('/'),'Invalid origin.',403)
            g.data=request.get_json()
            check(isinstance(g.data,dict))
        lock.acquire()
        g.locked=True
        g.db=db=connect()
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        g.book=b=Book(db,chain,vault,model)
        g.start=b.one('SELECT max(height) n FROM blocks')['n']
        if write and request.path!='/api/verify':
            check(chain.verify(db)['ok'],'Integrity check failed. Writes are locked.',409)
        if request.path in ['/api/register','/api/login','/api/samples']:
            return
        import hashlib
        g.token=hashlib.sha256(request.cookies.get('lw','').encode()).hexdigest()
        session=b.one('SELECT * FROM sessions WHERE token=? AND expires>?',g.token,time.time())
        check(session,'Please log in again.',401)
        g.user=b.user(session['uid'])
        check(g.user['status']=='Approved' and verified(b,g.user),'Account unavailable.',403)
        g.csrf=session['csrf']
        if write:
            check(secrets.compare_digest(request.headers.get('X-CSRF',''),g.csrf),'Invalid session token.',403)

    @app.after_request
    def finish(response):
        if 'db' in g:
            if response.status_code<400 or g.get('persist_error'):
                g.db.commit()
                if g.start!=g.book.one('SELECT max(height) n FROM blocks')['n']:
                    chain.checkpoint(g.db)
                    wake.set()
            else:
                g.db.rollback()
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
            'X-Frame-Options':'DENY','Referrer-Policy':'no-referrer',
            'Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.teardown_request
    def close(error):
        if 'db' in g:
            g.db.close()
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

    @app.get('/api/samples')
    def samples_api():
        taken={u['email'] for u in g.book.all('SELECT email FROM users')}
        return jsonify([dict(sample=i,profile=identity(i)) for i in range(1,301) if identity(i)['email'] not in taken][:12])

    def throttle(bucket,limit):
        g.db.execute('DELETE FROM attempts WHERE stamp<?',(time.time()-300,))
        check(g.book.one('SELECT count(*) n FROM attempts WHERE bucket=?',bucket)['n']<limit,
              'Too many attempts. Try again in five minutes.',429)
        g.db.execute('INSERT INTO attempts VALUES(?,?)',(bucket,time.time()))

    @app.post('/api/register')
    def register():
        throttle('register',25)
        return g.book.register(g.data),201

    @app.post('/api/login')
    def login():
        import hashlib
        uid,pwd=g.data.get('id'),g.data.get('password')
        check(isinstance(uid,str) and isinstance(pwd,str) and len(uid)<=24 and len(pwd)<=100)
        bucket='login:'+uid
        throttle(bucket,7)
        throttle('all-logins',100)
        row=g.book.one('SELECT * FROM users WHERE id=?',uid)
        if not check_password_hash(row['password'] if row else dummy,pwd) or not row:
            g.persist_error=True
            g.book.event('system','Login failed',subjectHash=hashlib.sha256(uid.encode()).hexdigest())
            raise Problem('Incorrect demo ID or password.',401)
        check(row['status']=='Approved','Account '+row['status'].lower()+'. Contact the demo administrator.',403)
        check(verified(g.book,row),'Identity verification failed.',403)
        g.db.execute('DELETE FROM attempts WHERE bucket=?',(bucket,))
        g.db.execute('DELETE FROM sessions WHERE expires<?',(time.time(),))
        token=secrets.token_urlsafe(32)
        csrf=secrets.token_urlsafe(24)
        g.db.execute('INSERT INTO sessions VALUES(?,?,?,?)',
                     (hashlib.sha256(token.encode()).hexdigest(),uid,int(time.time())+7200,csrf))
        g.book.event(uid,'Signed in')
        g.book.notify([uid],f'Login successful · {uid} · {row["role"]}')
        response=jsonify(role=row['role'],csrf=csrf)
        response.set_cookie('lw',token,max_age=7200,httponly=True,samesite='Strict',secure=request.is_secure)
        return response

    @app.post('/api/logout')
    def logout():
        g.db.execute('DELETE FROM sessions WHERE token=?',(g.token,))
        g.book.event(g.user['id'],'Signed out')
        response=jsonify(ok=True)
        response.delete_cookie('lw')
        return response

    @app.get('/api/dashboard')
    def overview():
        return dict(csrf=g.csrf,**dashboard(g.book,g.user))

    @app.post('/api/seen')
    def seen():
        g.db.execute('UPDATE notices SET seen=1 WHERE uid=?',(g.user['id'],))
        return dict(ok=True)

    @app.post('/api/verify')
    def verify():
        return chain.verify(g.db,g.data.get('tamper') is True)

    @app.post('/api/export')
    def export():
        check(g.user['role']=='admin','Administrator only.',403)
        g.book.event(g.user['id'],'Audit export requested')
        rows=g.book.all('SELECT * FROM blocks ORDER BY height')
        head={k:rows[-1][k] for k in ('height','hash')}
        return dict(blocks=rows,head=head,signature=chain.sign(head),publicKey=chain.public.public_bytes_raw().hex())

    @app.post('/api/preview')
    @app.post('/api/apply')
    def apply():
        check(g.user['role']=='borrower','Borrowers only.',403)
        if request.path.endswith('preview'):
            return g.book.assess(g.user['id'],g.data)[0]
        return g.book.apply(g.user['id'],g.data),201

    @app.post('/api/loans/<int:lid>/<action>')
    def execute(lid,action):
        try:
            return g.book.execute(g.user,lid,action,g.data)
        except Reverted as exc:
            g.db.rollback()
            g.db.execute('BEGIN IMMEDIATE')
            g.book.event(g.user['id'],'Contract reverted',lid,action=action,reason=str(exc))
            g.book.notify([g.user['id']],f'Contract reverted · #{lid} · {exc}')
            g.persist_error=True
            return jsonify(error=str(exc),reverted=True),409

    @app.post('/api/documents/<int:doc_id>')
    def retrieve(doc_id):
        doc=g.book.one('SELECT * FROM documents WHERE id=?',doc_id)
        check(doc and visible_doc(g.book,g.user,doc),'Document access denied.',403)
        data,replicas=vault.get(doc['cid'])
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
            g.db.execute('UPDATE products SET enabled=? WHERE category=?',(int(status=='Enabled'),cat))
            g.book.event(g.user['id'],'Product '+status.lower(),category=cat)
        else:
            check(isinstance(uid,str))
            target=g.book.user(uid)
            check(target and target['role']!='admin' and status in ['Approved','Rejected','Suspended'])
            if status!='Approved':
                check(not g.book.one("""SELECT l.id FROM loans l LEFT JOIN offers o ON l.id=o.loan AND o.lender=?
                        WHERE (l.owner=? OR o.state IN ('Accepted','Offered')) AND l.state IN ('Review','Accepted','Active')""",uid,uid)
                      and not g.book.one("""SELECT r.loan FROM routes r JOIN loans l ON l.id=r.loan
                        WHERE r.lender=? AND l.state='Review'""",uid),'Resolve open commitments first.',409)
                g.db.execute('DELETE FROM sessions WHERE uid=?',(uid,))
            g.db.execute('UPDATE users SET status=? WHERE id=?',(status,uid))
            g.book.event(g.user['id'],'Account '+status.lower(),account=uid)
            g.book.notify([uid],f'Account {status.lower()} · {uid}')
        return dict(message=status)

    return app


if __name__=='__main__':
    app=create_app()
    print('Local admin credentials in runtime/admin.txt. Use synthetic data only.',flush=True)
    app.run(host='127.0.0.1',port=int(os.getenv('PORT','5050')),debug=False,use_reloader=False)
