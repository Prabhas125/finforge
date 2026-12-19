"""Five-role OTP enrollment regression, using synthetic inboxes and no network."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash
from app import create_app
from test_workflow import Client
from finance import profile


class DemoRoster(unittest.TestCase):
    def test_five_role_login_and_invited_enrollment(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            emails={uid:uid+'@demo.example.test' for uid in ('user','lender','admin','business','bank')}
            passwords={'user':'User123!','lender':'Lender123!','admin':'Admin123!',
                       'business':'BizDemo!123456','bank':'BankDemo!123456'}
            invites={uid:dict(id=uid,email=emails[uid],name='Demo '+uid,kind='Business',
                              lender_type=typ,role=role,phone='DEMO-555-1234',business_type='Demo services',
                              password_hash=generate_password_hash(passwords[uid]))
                     for uid,typ,role in [('business','Business','both'),('bank','Bank','lender')]}
            (root/'demo_invites.json').write_text(json.dumps(invites),encoding='utf-8')
            env=dict(DATABASE_MODE='offline',OTP_TRANSPORT='brevo',BREVO_SMTP_LOGIN='fake-login',
                     BREVO_SMTP_KEY='fake-key',BREVO_SENDER='sender@example.test')
            for uid in ('user','lender','admin'):
                env['OTP_TO_'+uid.upper()]=emails[uid]
                env['OTP_BIND_'+uid.upper()]='1'
            app=create_app(root,env)
            ext=app.extensions
            snapshot=ext['store'].begin
            clients={uid:Client(app) for uid in emails}
            try:
                with patch.object(ext['codes'],'send_email') as mail:
                    def start(uid,purpose):
                        ch=clients[uid].post('login',202,id=uid,password=passwords[uid])
                        self.assertEqual(ch['purpose'],purpose)
                        self.assertEqual(mail.call_args.args[0],emails[uid])
                        self.assertNotIn('code',ch)
                        return ch,re.search(r'code is (\d{6})',mail.call_args.args[2])[1]

                    def finish(uid,ch,code,status=200):
                        result=clients[uid].post('otp/verify',status,challenge=ch['challenge'],code=code)
                        if status==200:
                            clients[uid].headers['X-CSRF']=result['csrf']
                        return result

                    for uid in ('admin','user','lender'):
                        old=snapshot().get('users',uid)
                        ch,code=start(uid,'activate')
                        self.assertEqual(snapshot().get('users',uid)['email'],old['email'])
                        finish(uid,ch,code)
                        new=snapshot().get('users',uid)
                        self.assertEqual(new['email'],emails[uid])
                        self.assertEqual(new['password'],old['password'])
                        self.assertTrue(profile(new)['email_verified'])
                        self.assertTrue(ext['chain'].verify(snapshot())['ok'])
                        clients[uid].dashboard()
                    admin=clients['admin']
                    guest=Client(app)
                    guest.post('register',409,id='otherdemo',email=emails['business'],password='SyntheticDemo!123')
                    guest.post('register',409,id='bank',email='other@example.test',password='SyntheticDemo!123')
                    for uid,role,typ in [('business','borrower','Business'),('bank','lender','Bank')]:
                        clients[uid].post('login',401,id=uid,password='Incorrect123!')
                        ch,code=start(uid,'register')
                        self.assertIsNone(snapshot().get('users',uid))
                        clients[uid].post('otp/verify',401,challenge=ch['challenge'],code='123456' if code!='123456' else '000000')
                        self.assertIsNone(snapshot().get('users',uid))
                        self.assertEqual(finish(uid,ch,code,201)['status'],'Pending')
                        row=snapshot().get('users',uid)
                        self.assertEqual((row['email'],row['role'],profile(row)['lender_type']),(emails[uid],role,typ))
                        self.assertTrue(profile(row)['email_verified'])
                        clients[uid].post('login',403,id=uid,password=passwords[uid])
                        admin.post('admin',id=uid,status='Approved')
                        ch,code=start(uid,'login')
                        finish(uid,ch,code)
                        clients[uid].dashboard()
                        self.assertTrue(ext['chain'].verify(snapshot())['ok'])
                    self.assertEqual(len(snapshot().rows('users')),5)
                    self.assertEqual(len([b for b in snapshot().rows('blocks') if b['event']=='Contact email verified']),3)
            finally:
                ext['stop'].set();ext['wake'].set();ext['worker'].join(10)
                for node in [*ext['vault'].peers,ext['mail'].server]:
                    node.shutdown();node.server_close()
