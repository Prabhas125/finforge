"""End-to-end tests using isolated synthetic accounts and no external email."""
import csv
import io
import re
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch,Mock

from app import create_app
from test_workflow import Client
from otp import Codes,COOLDOWN,mailbox
from database import Store
from service import Problem


class Messaging(unittest.TestCase):
    settings={'DATABASE_MODE':'offline','OTP_TRANSPORT':'local','CHAT_ADMIN_TRANSCRIPTS':'0'}

    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.settings=dict(cls.settings)
        cls.app=create_app(cls.root,cls.settings)
        cls.admin=Client(cls.app).login('admin')
        cls.users={}
        for uid,kind,typ,role in [('alice','Individual','Individual','borrower'),
                                  ('bobby','Individual','Individual','lender'),
                                  ('companya','Business','Business','borrower'),
                                  ('companyb','Business','Business','both'),
                                  ('bankone','Business','Bank','lender'),
                                  ('banktwo','Business','Bank','lender')]:
            client=Client(cls.app)
            ch=client.post('register',202,**cls.fields(uid,kind,typ,role))
            assert not cls.app.extensions['store'].begin().get('users',uid)
            client.complete(ch,201)
            if role!='borrower':cls.admin.post('admin',id=uid,status='Approved')
            cls.users[uid]=client.login(uid,'Demonstration!123')

    @classmethod
    def tearDownClass(cls):
        ext=cls.app.extensions
        ext['stop'].set();ext['wake'].set();ext['worker'].join(10)
        for node in [*ext['vault'].peers,ext['mail'].server]:
            node.shutdown();node.server_close()
        cls.tmp.cleanup()

    @staticmethod
    def fields(uid,kind='Individual',typ='Individual',role='borrower',email=None):
        return dict(id=uid,kind=kind,lender_type=typ,role=role,name='Synthetic '+uid,
                    email=email or uid+'+demo@example.test',phone='DEMO-555-1234',password='Demonstration!123',
                    business_type='Demo trading')

    def db(self):
        return self.app.extensions['store'].begin()

    def conversation(self,a,b):
        client=self.users[a]
        r=client.c.post('/api/messages/conversations',json={'user_id':b},headers=client.headers)
        self.assertIn(r.status_code,(200,201),r.json)
        return r.json['id']

    def send(self,sender,cid,text,nonce=None):
        return self.users[sender].post(f'messages/conversations/{cid}/send',201,content=text,
                                      nonce=nonce or secrets.token_urlsafe(20))['message']

    def get(self,uid,path,status=200):
        r=self.users[uid].c.get('/api/'+path)
        self.assertEqual(r.status_code,status,r.json)
        return r.json

    def notify_status(self,mid):
        until=time.monotonic()+20
        while time.monotonic()<until:
            rows=self.db().rows('chat_notifications',message=mid)
            if rows and rows[0]['status'] not in ('queued','sending'):
                return rows[0]['status']
            time.sleep(.1)
        self.fail('Notification worker did not complete')

    def test_01_universal_registration_and_otp(self):
        self.assertEqual(COOLDOWN,60)
        self.assertTrue(mailbox('any.name+demo@example.test'))
        self.assertFalse(mailbox('a..b@example.test'))
        self.assertFalse(mailbox('a@-bad.example'))
        for uid in ('alice','companya','bankone'):
            record=self.db().get('users',uid)
            self.assertTrue(record['account_number'].startswith('ACCT-DEMO-'))
            self.assertTrue(self.db().get('bank_accounts',record['account_number']))
        codes=self.app.extensions['codes']
        # No real relay connection: record the exact recipient and verification code.
        guest=Client(self.app)
        with patch.object(codes,'mode','brevo'),patch.object(codes,'send_email') as mail:
            email='unlisted+new@example.test'
            ch=guest.post('register',202,**self.fields('unlisted',email=email))
            self.assertEqual(mail.call_args.args[0],email)
            code=re.search(r'code is (\d{6})',mail.call_args.args[2])[1]
            self.assertNotIn('code',ch)
            self.assertIsNone(self.db().get('users','unlisted'))
            self.assertEqual(len(self.db().rows('challenges',uid='unlisted')[0]['signature']),64)
            guest.post('otp/resend',429,challenge=ch['challenge'])
            guest.post('register',429,**self.fields('sameemail',email=email))
            guest.post('otp/verify',401,challenge=ch['challenge'],code='000001' if code=='000000' else '000000')
            guest.post('otp/verify',201,challenge=ch['challenge'],code=code)
            guest.post('otp/verify',410,challenge=ch['challenge'],code=code)
            guest.post('register',409,**self.fields('unlisted',email=email))
            guest.post('register',409,**self.fields('duplicate',email=email))
            # Login uses the verified registered address, not a private route.
            ch=guest.post('login',202,id='unlisted',password='Demonstration!123')
            self.assertEqual(mail.call_args.args[0],email)
            code=re.search(r'code is (\d{6})',mail.call_args.args[2])[1]
            guest.post('otp/verify',200,challenge=ch['challenge'],code=code)
            business=Client(self.app)
            company_email='unlisted.business+new@example.test'
            ch=business.post('register',202,**self.fields('newcompany','Business','Business','borrower',company_email))
            self.assertEqual(mail.call_args.args[0],company_email)
            code=re.search(r'code is (\d{6})',mail.call_args.args[2])[1]
            business.post('otp/verify',201,challenge=ch['challenge'],code=code)
            self.assertTrue(self.db().get('users','newcompany')['account_number'].startswith('ACCT-DEMO-'))
        client=Client(self.app)
        ch=client.post('register',202,**self.fields('expired'))
        with patch('otp.time.time',return_value=time.time()+301):
            client.post('otp/verify',410,challenge=ch['challenge'],code='123456')
        self.assertIsNone(self.db().get('users','expired'))
        ch=client.post('register',202,**self.fields('attempts'))
        for _ in range(5):client.post('otp/verify',401,challenge=ch['challenge'],code='invalid')
        client.post('otp/verify',410,challenge=ch['challenge'],code='123456')

    def test_02_all_account_pairings_and_persistence(self):
        for left,right in [('alice','bobby'),('alice','companya'),('companya','companyb'),
                           ('bankone','banktwo'),('bankone','alice'),('companyb','banktwo')]:
            cid=self.conversation(left,right)
            self.assertEqual(cid,self.conversation(right,left))
            nonce=secrets.token_urlsafe(20)
            message=self.send(left,cid,'Discussion for fictional lending',nonce)
            again=self.users[left].post(f'messages/conversations/{cid}/send',content=message['content'],nonce=nonce)
            self.assertEqual(again['message']['id'],message['id'])
            self.assertEqual(len(self.db().rows('chat_notifications',message=message['id'])),1)
            self.assertGreaterEqual(self.get(right,'messages/summary')['unread'],1)
            history=self.get(right,f'messages/conversations/{cid}')
            self.assertEqual(history['messages'][-1]['content'],message['content'])
            self.users[right].post(f'messages/conversations/{cid}/receipt',ids=[message['id']],read=False)
            self.assertEqual(self.get(left,f'messages/conversations/{cid}')['messages'][-1]['status'],'delivered')
            self.users[right].post(f'messages/conversations/{cid}/receipt',ids=[message['id']],read=True)
            row=self.get(left,f'messages/conversations/{cid}')['messages'][-1]
            self.assertEqual(row['status'],'read');self.assertTrue(row['read_at']);self.assertTrue(row['delivered_at'])
            self.assertEqual(self.notify_status(message['id']),'delivered')
        self.users['alice'].post('logout');self.users['alice'].login('alice','Demonstration!123')
        self.assertGreaterEqual(len(self.get('alice','messages/conversations')['conversations']),3)

    def test_03_transcripts_and_authorization(self):
        cid=self.conversation('alice','bobby')
        message=self.send('alice',cid,'=1+1\n<em>Fictional meeting</em>')
        for fmt in ('txt','csv','pdf'):
            r=self.users['alice'].c.post(f'/api/messages/conversations/{cid}/transcript',json={'format':fmt},headers=self.users['alice'].headers)
            self.assertEqual(r.status_code,200,r.get_data()[:100]);self.assertIn('attachment',r.headers['Content-Disposition'])
            if fmt=='pdf':
                import pymupdf
                with pymupdf.open(stream=r.data,filetype='pdf') as doc:
                    self.assertIn('Fictional meeting',' '.join(p.get_text() for p in doc))
            elif fmt=='txt':self.assertIn(b'<em>Fictional meeting</em>',r.data)
            else:
                rows=list(csv.reader(io.StringIO(r.data.decode('utf-8-sig'))))
                self.assertTrue(any(row[-1].startswith("'=1+1") for row in rows[1:]))
        intruder=self.users['bankone']
        self.assertEqual(intruder.c.get(f'/api/messages/conversations/{cid}').status_code,404)
        intruder.post(f'messages/conversations/{cid}/send',404,content='not allowed',nonce=secrets.token_urlsafe(20))
        intruder.post(f'messages/conversations/{cid}/transcript',404,format='txt')
        self.users['alice'].post(f'messages/conversations/{cid}/receipt',403,ids=[message['id']],read=True)
        self.assertEqual(Client(self.app).c.get('/api/messages/summary').status_code,401)
        self.assertEqual(self.admin.c.get(f'/api/messages/conversations/{cid}').status_code,404)
        self.admin.post(f'messages/conversations/{cid}/transcript',404,format='txt')
        self.assertEqual(intruder.c.get('/api/messages/admin').status_code,403)
        monitor=self.admin.c.get('/api/messages/admin').json
        self.assertIn('total_messages',monitor)
        self.assertNotIn('Fictional meeting',str(monitor))
        with patch.dict(self.settings,{'CHAT_ADMIN_TRANSCRIPTS':'1'}):
            self.admin.post(f'messages/conversations/{cid}/transcript',404,format='txt')
            r=self.admin.c.post(f'/api/messages/conversations/{cid}/transcript',headers=self.admin.headers,json={'format':'txt','reason':'security_review'})
            self.assertEqual(r.status_code,200,r.json)
        self.assertTrue(self.db().rows('chat_audit',event='admin_transcript_downloaded',conversation=cid))
        self.assertEqual(self.notify_status(message['id']),'delivered')
        self.assertTrue(self.app.extensions['chain'].verify(self.db())['ok'])

    def test_04_email_failure_and_privacy(self):
        cid=self.conversation('companyb','companya')
        codes=self.app.extensions['codes']
        with patch.object(codes,'send_email',side_effect=OSError('mock SMTP failure')) as send:
            row=self.send('companyb',cid,'Confidential demo message')
            self.assertEqual(self.notify_status(row['id']),'failed')
            call=send.call_args.args
            self.assertEqual(call[0],self.db().get('users','companya')['email'])
            self.assertIn('companyb',call[1]);self.assertNotIn(row['content'],call[2])
            self.get('companya',f'messages/conversations/{cid}')
            self.get('companya','messages/summary')
            self.assertEqual(send.call_count,1)
        self.assertTrue(self.db().get('messages',row['id']))
        # Mock the live transport and verify the queued alert is addressed to
        # the mailbox verified during the registration OTP (reserved sample domain).
        with patch.object(codes,'mode','brevo'),patch.object(codes,'send_email') as relay:
            recipient=Client(self.app);email='message-recipient@example.com'
            ch=recipient.post('register',202,**self.fields('relayrecipient',email=email))
            otp=re.search(r'code is (\d{6})',relay.call_args.args[2])[1]
            recipient.post('otp/verify',201,challenge=ch['challenge'],code=otp)
            ch=recipient.post('login',202,id='relayrecipient',password='Demonstration!123')
            otp=re.search(r'code is (\d{6})',relay.call_args.args[2])[1]
            recipient.headers['X-CSRF']=recipient.post('otp/verify',200,challenge=ch['challenge'],code=otp)['csrf']
            relay.reset_mock()
            cid=self.users['alice'].post('messages/conversations',201,user_id='relayrecipient')['id']
            row=self.send('alice',cid,'Never disclose this message text')
            self.assertEqual(self.notify_status(row['id']),'delivered')
            relay.assert_called_once()
            args=relay.call_args.args
            self.assertEqual(args[0],email);self.assertEqual(args[1],'New Message on Lendwell – alice')
            self.assertNotIn(row['content'],args[2]);self.assertIn('IST',args[2])

    def test_05_pagination_and_authorized_delivery(self):
        cid=self.conversation('banktwo','bankone')
        for i in range(52):self.send('banktwo',cid,'Page fixture '+str(i))
        latest=self.get('bankone',f'messages/conversations/{cid}')
        self.assertEqual(len(latest['messages']),50)
        first=self.get('bankone',f'messages/conversations/{cid}?before={latest["next_before"]}')
        self.assertGreaterEqual(len(first['messages']),2)
        self.assertLess(first['messages'][-1]['id'],latest['messages'][0]['id'])
        self.assertEqual(self.notify_status(latest['messages'][-1]['id']),'delivered')


class RelayTest(unittest.TestCase):
    def test_smtp_message_notification(self):
        with tempfile.TemporaryDirectory() as folder:
            codes=Codes(Path(folder),dict(OTP_TRANSPORT='brevo',BREVO_SMTP_LOGIN='synthetic',BREVO_SMTP_KEY='test-key',BREVO_SENDER='sender@example.test'),Mock())
            with patch('otp.smtplib.SMTP') as smtp:
                codes.send_email('receiver@example.test','New Message on Lendwell – company','Please sign in to view your message.','<test@lendwell.local>')
                relay=smtp.return_value.__enter__.return_value
                relay.starttls.assert_called_once()
                relay.login.assert_called_once_with('synthetic','test-key')
                self.assertEqual(str(relay.send_message.call_args.args[0]['To']),'receiver@example.test')

    def test_otp_email_and_ip_rate_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);db=Store(root,{'DATABASE_MODE':'offline'}).begin()
            code=Codes(root,{'OTP_TRANSPORT':'local'},Mock())
            now=int(time.time());email='limit@example.test';ip='192.0.2.10'
            for _ in range(6):db.add('attempts',bucket='otp-email:'+code.mac(email),stamp=now)
            with self.assertRaises(Problem) as exc:
                code.issue(db,'newuid',email,'register',{},ip=ip)
            self.assertEqual(exc.exception.status,429)
            for _ in range(90):db.add('attempts',bucket='otp-ip:'+code.mac(ip),stamp=now)
            with self.assertRaises(Problem) as exc:
                code.issue(db,'otheruid','other@example.test','register',{},ip=ip)
            self.assertEqual(exc.exception.status,429)
