"""Run python -m unittest -v. All state, credentials and messages are temporary."""
import json
import re
from unittest.mock import patch
import tempfile
import time
import unittest
from pathlib import Path
from email.parser import BytesParser
from email.policy import default

from app import create_app
from database import Conflict
from risk import ROOT,RiskModel,LABELS


class Client:
    def __init__(self,app):
        self.app=app
        self.root=app.extensions['root']
        self.c=app.test_client()
        self.headers={'X-Lendwell':'demo'}

    def post(self,path,expected=200,**data):
        r=self.c.post('/api/'+path,json=data,headers=self.headers)
        assert r.status_code==expected,(r.status_code,expected,r.json)
        return r.json

    def password(self,uid):
        if uid=='admin':
            return (self.root/'admin.txt').read_text().splitlines()[1]
        return dict(line.split() for line in (self.root/'accounts.txt').read_text().splitlines())[uid]

    def code(self,challenge):
        for path in sorted((self.root/'mailbox').glob('*.eml'),key=lambda p:p.stat().st_mtime_ns,reverse=True):
            mail=BytesParser(policy=default).parsebytes(path.read_bytes())
            if str(mail['To'])==challenge['alias'] and 'verification' in str(mail['Subject']):
                return re.search(r'code is ([0-9]{6})',mail.get_content())[1]
        raise AssertionError('Missing test message')

    def complete(self,ch,status=200):
        return self.post('otp/verify',status,challenge=ch['challenge'],code=self.code(ch))

    def login(self,uid,pwd=None):
        challenge=self.post('login',202,id=uid,password=pwd or self.password(uid))
        self.headers['X-CSRF']=self.complete(challenge)['csrf']
        return self

    def registration_fields(self,**fields):
        uid=fields['id']
        if 'account_number' not in fields:
            db=self.app.extensions['store'].begin()
            linked={u.get('account_number') for u in db.rows('users')}
            typ=fields.get('lender_type','Individual')
            fields['account_number']=next(a['account_number'] for a in db.rows('bank_accounts',kind=typ)
                                          if a['account_number'] not in linked)
        prefix='ID' if fields.get('kind','Individual')=='Individual' else 'ORG'
        defaults=dict(name='Synthetic '+uid,email=uid+'@example.test',phone='DEMO-555-1234',
                      identity=f'{prefix}-DEMO-{uid.upper()}',password='SyntheticDemo!123')
        return dict(defaults,**fields)

    def register(self,**fields):
        fields=self.registration_fields(**fields)
        result=self.complete(self.post('register',202,**fields),201)
        return dict(result,password=fields['password'])

    def dashboard(self):
        r=self.c.get('/api/dashboard')
        assert r.status_code==200,r.json
        return r.json


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.app=create_app(cls.root,{'DATABASE_MODE':'offline'})
        cls.app.testing=True
        cls.admin=Client(cls.app).login('admin',(cls.root/'admin.txt').read_text().splitlines()[1])

    @classmethod
    def tearDownClass(cls):
        ext=cls.app.extensions
        ext['stop'].set()
        ext['wake'].set()
        ext['worker'].join(5)
        for server in ext['vault'].peers+[ext['mail'].server]:
            if server:
                server.shutdown()
                server.server_close()
        cls.tmp.cleanup()

    def test_01_identity_and_authorization(self):
        c=Client(self.app)
        self.assertEqual(c.c.get('/api/dashboard').status_code,401)
        c.post('register',400,id='otheradmin',role='admin')
        sample=c.c.get('/api/samples').json[0]
        c.post('register',400,role='borrower',id='wrong',sample=1,profile={})
        credentials=c.register(role='borrower',id='trial',attachment='DEMO: Identity sample',**sample)
        type(self).trial_password=credentials['password']
        c.login('trial',credentials['password'])
        self.assertTrue(c.dashboard()['me']['verified'])
        c.post('admin',403,id='trial',status='Approved')
        self.assertEqual(c.c.post('/api/logout',json={},headers={'X-Lendwell':'demo'}).status_code,403)
        c.post('logout')
        self.assertEqual(c.c.get('/api/dashboard').status_code,401)
        c.post('login',401,id='trial',password='Demo!wrong')

    def test_02_pending_lender_and_products(self):
        c=Client(self.app)
        info=c.register(id='pine',role='lender',category='Home',name='Pine Demo')
        c.post('login',403,id='pine',password=info['password'])
        self.admin.post('admin',id='pine',status='Approved')
        c.login('pine',info['password'])
        c.post('apply',403)
        self.admin.post('admin',id='pine',status='Suspended')
        self.assertEqual(c.c.get('/api/dashboard').status_code,401)
        self.admin.post('admin',category='Gold',status='Paused')
        Client(self.app).login('user').post('apply',400,category='Gold')
        self.admin.post('admin',category='Gold',status='Enabled')

    def test_03_contract_and_storage(self):
        extra=Client(self.app).register(id='personal2',role='lender',category='Personal',name='Second Personal')
        self.admin.post('admin',id='personal2',status='Approved')
        type(self).personal2_password=extra['password']
        b,a=[Client(self.app).login(s) for s in ['user','lender']]
        c=Client(self.app).login('personal2',extra['password'])
        x=Client(self.app).login('trial',self.trial_password)
        body=dict(category='Personal',amount=450000,months=24,income=65000,employment='Demo Studio',
                  ifsc='DEMO0000001',attachment='DEMO: fictional statement')
        b.post('apply',400,**dict(body,attachment='Private document'))
        preview=b.post('preview',**body)
        submitted=b.post('apply',201,**body)
        self.assertEqual(preview,submitted['risk'])
        self.assertNotIn('identity',preview['inputs'])
        lid=submitted['loan']
        path=f'loans/{lid}/'
        self.assertFalse(x.dashboard()['loans'])
        x.post(path+'decline',403,reason='Unavailable')
        b.post(path+'disburse',403)
        a.post(path+'disburse',409)
        b.post(path+'repay',409,amount=10)
        self.assertFalse(b.dashboard()['loans'][0]['transfers'])
        for u,rate in [(a,880),(c,920)]:
            u.post(path+'offer',bps=rate,reason='Reviewed profile',terms='Monthly payments')
        a.post(path+'offer',409,bps=700,reason='Duplicate',terms='Monthly')
        self.assertEqual(len(a.dashboard()['loans'][0]['offers']),1)
        offers=b.dashboard()['loans'][0]['offers']
        self.assertEqual(len(offers),2)
        b.post(path+'reject',offer=offers[1]['id'])
        b.post(path+'accept',offer=offers[0]['id'])
        b.post(path+'accept',409,offer=offers[1]['id'])
        c.post(path+'disburse',409)
        a.post(path+'disburse',409,testOnly=True)
        a.post(path+'disburse')
        a.post(path+'disburse',409)
        item=b.dashboard()['loans'][0]
        b.post(path+'repay',409,amount=item['total']+1)
        b.post(path+'repay',amount=item['schedule']['due'],expectedPaid=0)
        b.post(path+'repay',409,amount=item['schedule']['due'],expectedPaid=0)
        b.post(path+'repay',amount=item['total']-item['schedule']['due'])
        fresh=b.dashboard()
        row=fresh['loans'][0]
        self.assertEqual((row['state'],row['paid'],len(row['transfers'])),('Completed',row['total'],3))
        self.assertTrue(any(k['event']=='Contract reverted' for k in fresh['blocks']))
        self.assertTrue(b.post('verify')['ok'])
        self.assertFalse(b.post('verify',tamper=True)['ok'])
        self.assertTrue(b.post('verify')['ok'])
        agreement=next(d for d in fresh['docs'] if d['name']=='Loan agreement')
        key=agreement['cid']
        doc='documents/'+str(agreement['id'])
        x.post(doc,403)
        c.post(doc,403)
        self.assertEqual(a.post(doc)['replicas'],[1,2,3])
        (self.root/'peer-1'/key).write_bytes(b'changed copy')
        recovered=b.post(doc)
        self.assertEqual(recovered['replicas'],[2,3])
        self.assertEqual(json.loads(recovered['text'])['principal'],body['amount'])
        for d in self.admin.dashboard()['docs']:
            self.assertEqual(self.admin.post('documents/'+str(d['id']))['cid'],d['cid'])
        print('Loan',lid,row['state'],'| paid',row['paid'],'| transfers',len(row['transfers']))
        print('Agreement',key,'| healthy peers after corruption',recovered['replicas'])
        print('Local signed chain',b.post('verify'),'| modified copy',b.post('verify',tamper=True))

    def test_04_all_declined(self):
        b=Client(self.app).login('user')
        lid=b.post('apply',201,category='Personal',amount=100000,months=18,income=65000,
                   employment='Demo',ifsc='DEMO0000001')['loan']
        Client(self.app).login('lender').post(f'loans/{lid}/decline',reason='Sample reason')
        Client(self.app).login('personal2',self.personal2_password).post(f'loans/{lid}/decline',reason='Sample reason')
        self.assertEqual(b.dashboard()['loans'][0]['state'],'Rejected')

    def test_05_snapshot_tamper_lock(self):
        if not self.admin.dashboard()['loans']:
            Client(self.app).login('user').post('apply',201,category='Personal',amount=120000,
                months=60,income=80000,employment='Studio',ifsc='DEMO0000001')
        store=self.app.extensions['store']
        with store.lock:
            db=store.begin()
            db.get('blocks',1)['event']='changed'
            with self.assertRaises(Conflict):
                db.commit()
            db.rollback()
            db.get('loans',1)['amount']+=1
            db.commit()
            self.assertFalse(self.admin.post('verify')['ok'])
            self.admin.post('seen',409)
            db=store.begin()
            db.get('loans',1)['amount']-=1
            db.commit()
            self.assertTrue(self.admin.post('verify')['ok'])

    def test_06_smtp_and_notices(self):
        for _ in range(80):
            if all(n['mail']=='delivered' for n in self.admin.dashboard()['notices']):
                break
            time.sleep(.1)
        self.assertTrue(all(n['mail']=='delivered' for n in self.admin.dashboard()['notices']))
        mails=[BytesParser(policy=default).parsebytes(p.read_bytes()) for p in (self.root/'mailbox').glob('*.eml')]
        self.assertTrue(any('Registration successful' in m.get_content() for m in mails))
        self.assertTrue(any('Login successful' in m.get_content() for m in mails))
        self.assertFalse(any('Demo!' in m.get_content() for m in mails))
        self.admin.post('seen')
        self.assertTrue(all(n['seen'] for n in self.admin.dashboard()['notices']))

    def test_07_model_examples(self):
        m=RiskModel()
        rows=json.loads((ROOT/'predictions.json').read_text())
        self.assertEqual([m.predict(r['inputs'])['label'] for r in rows],LABELS)
        for r in rows:
            self.assertAlmostEqual(sum(r['probabilities']),100,places=1)

    def test_08_offline_verifier(self):
        from audit import verify
        Client(self.app).login('user').post('export',403)
        bundle=self.admin.post('export')
        key=self.app.extensions['chain'].public.public_bytes_raw().hex()
        self.assertTrue(verify(bundle,key))
        bundle['blocks'][0]['actor']='altered'
        self.assertFalse(verify(bundle,key))


    def test_09_otp_controls(self):
        c=Client(self.app)
        for uid in ['user','lender','admin']:
            ch=c.post('login',202,id=uid,password=c.password(uid))
            self.assertNotIn('code',ch)
            self.assertEqual(c.c.get('/api/dashboard').status_code,401)
            c.post('otp/resend',429,challenge=ch['challenge'])
            otp=c.code(ch)
            wrong='000001' if otp=='000000' else '000000'
            c.post('otp/verify',401,challenge=ch['challenge'],code=wrong)
            c.headers['X-CSRF']=c.complete(ch)['csrf']
            self.assertEqual(c.dashboard()['me']['id'],uid)
            c.post('otp/verify',410,challenge=ch['challenge'],code=otp)
            c.post('logout')

    def test_10_registration_is_pending_until_code(self):
        c=Client(self.app)
        ch=c.post('register',202,**c.registration_fields(id='newpine',role='lender',name='Pine'))
        self.assertNotIn('Pine',self.app.extensions['store'].begin().rows('challenges')[0]['data'])
        self.assertFalse(any(u['id']=='newpine' for u in self.admin.dashboard()['users']))
        with patch('otp.time.time',return_value=time.time()+61):
            renewed=c.post('otp/resend',202,challenge=ch['challenge'])
        c.post('otp/verify',410,challenge=ch['challenge'],code=c.code(ch))
        with patch('otp.time.time',return_value=time.time()+400):
            c.post('otp/verify',410,challenge=renewed['challenge'],code=c.code(renewed))
        renewed=c.post('register',202,**c.registration_fields(id='pineattempts',role='lender',name='Pine Attempts'))
        for _ in range(5):
            c.post('otp/verify',401,challenge=renewed['challenge'],code='invalid')
        c.complete(renewed,410)

    def test_11_smtp_failure_is_closed(self):
        c=Client(self.app)
        with patch.object(self.app.extensions['mail'],'send',side_effect=OSError()):
            c.post('login',503,id='lender',password=c.password('lender'))
        self.assertEqual(c.c.get('/api/dashboard').status_code,401)

    def test_12_seed_roster(self):
        users=self.admin.dashboard()['users']
        self.assertTrue({'admin','user','lender'} <= {u['id'] for u in users})
        self.assertFalse(any(u['id'] in ['borrower','demo1','demo2','demo3','demo4'] for u in users))


if __name__=='__main__':
    unittest.main(verbosity=2)
