"""Run python -m unittest -v. All state, credentials and messages are temporary."""
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from email.parser import BytesParser
from email.policy import default

from app import create_app
from seed import DEMO
from risk import ROOT,RiskModel,LABELS


class Client:
    def __init__(self,app):
        self.c=app.test_client()
        self.headers={'X-Lendwell':'demo'}

    def post(self,path,expected=200,**data):
        r=self.c.post('/api/'+path,json=data,headers=self.headers)
        assert r.status_code==expected,(r.status_code,expected,r.json)
        return r.json

    def login(self,uid,pwd=DEMO):
        self.headers['X-CSRF']=self.post('login',id=uid,password=pwd)['csrf']
        return self

    def dashboard(self):
        r=self.c.get('/api/dashboard')
        assert r.status_code==200,r.json
        return r.json


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.app=create_app(cls.root,samples=False)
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
        credentials=c.post('register',201,role='borrower',id='trial',attachment='DEMO: Identity sample',**sample)
        c.login('trial',credentials['password'])
        self.assertTrue(c.dashboard()['me']['verified'])
        c.post('admin',403,id='trial',status='Approved')
        self.assertEqual(c.c.post('/api/logout',json={},headers={'X-Lendwell':'demo'}).status_code,403)
        c.post('logout')
        self.assertEqual(c.c.get('/api/dashboard').status_code,401)
        c.post('login',401,id='trial',password='Demo!wrong')

    def test_02_pending_lender_and_products(self):
        c=Client(self.app)
        info=c.post('register',201,id='pine',role='lender',category='Home',name='Pine Demo')
        c.post('login',403,id='pine',password=info['password'])
        self.admin.post('admin',id='pine',status='Approved')
        c.login('pine',info['password'])
        c.post('apply',403)
        self.admin.post('admin',id='pine',status='Suspended')
        self.assertEqual(c.c.get('/api/dashboard').status_code,401)
        self.admin.post('admin',category='Gold',status='Paused')
        Client(self.app).login('borrower').post('apply',400,category='Gold')
        self.admin.post('admin',category='Gold',status='Enabled')

    def test_03_contract_and_storage(self):
        b,a,c,x=[Client(self.app).login(s) for s in ['borrower','personal1','personal2','home2']]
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
        print('Live chain',b.post('verify'),'| modified copy',b.post('verify',tamper=True))

    def test_04_all_declined(self):
        b=Client(self.app).login('borrower')
        lid=b.post('apply',201,category='Education',amount=100000,months=18,income=65000,
                   employment='Demo',ifsc='DEMO0000001')['loan']
        for uid in ['education1','education2']:
            Client(self.app).login(uid).post(f'loans/{lid}/decline',reason='Sample reason')
        self.assertEqual(b.dashboard()['loans'][0]['state'],'Rejected')

    def test_05_snapshot_tamper_lock(self):
        if not self.admin.dashboard()['loans']:
            Client(self.app).login('borrower').post('apply',201,category='Home',amount=120000,
                months=60,income=80000,employment='Studio',ifsc='DEMO0000001')
        db=sqlite3.connect(self.root/'lendwell.db')
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE blocks SET event='changed' WHERE height=1")
            db.rollback()
            db.execute('UPDATE loans SET amount=amount+1 WHERE id=1')
            db.commit()
            self.assertFalse(self.admin.post('verify')['ok'])
            self.admin.post('seen',409)
            db.execute('UPDATE loans SET amount=amount-1 WHERE id=1')
            db.commit()
            self.assertTrue(self.admin.post('verify')['ok'])
        finally:
            db.close()

    def test_06_smtp_and_notices(self):
        for _ in range(80):
            if all(n['mail']=='delivered' for n in self.admin.dashboard()['notices']):
                break
            time.sleep(.1)
        self.assertTrue(all(n['mail']=='delivered' for n in self.admin.dashboard()['notices']))
        mails=[BytesParser(policy=default).parsebytes(p.read_bytes()) for p in (self.root/'mailbox').glob('*.eml')]
        self.assertTrue(any('Registration successful' in m.get_content() for m in mails))
        self.assertTrue(any('Login successful' in m.get_content() for m in mails))
        self.assertFalse(any(DEMO in m.get_content() for m in mails))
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
        Client(self.app).login('borrower').post('export',403)
        bundle=self.admin.post('export')
        key=self.app.extensions['chain'].public.public_bytes_raw().hex()
        self.assertTrue(verify(bundle,key))
        bundle['blocks'][0]['actor']='altered'
        self.assertFalse(verify(bundle,key))


if __name__=='__main__':
    unittest.main(verbosity=2)
