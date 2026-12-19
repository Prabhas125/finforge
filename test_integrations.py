"""Offline protocol tests. No provider endpoints or production email accounts are contacted."""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch,MagicMock

from app import create_app
from database import Store,Conflict,Firebase,Unavailable
from otp import Codes
from service import Problem
from test_workflow import Client


class ConditionalJSON(BaseHTTPRequestHandler):
    """HTTP test double for Firebase's REST ETag operations."""
    def log_message(self,*args):
        pass

    def check(self):
        return (self.path=='/lendwell/v2.json?ns=demo-lendwell-default-rtdb'
                and self.headers.get('Authorization')=='Bearer owner')

    def answer(self):
        raw=json.dumps(self.server.data,sort_keys=True).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('ETag',self.server.tag)
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.check() or self.headers.get('X-Firebase-ETag')!='true':
            return self.send_error(400)
        self.answer()

    def do_PUT(self):
        if not self.check() or self.headers.get('If-Match')!=self.server.tag:
            return self.send_error(412)
        value=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.data=value
        self.server.version+=1
        self.server.tag=f'"revision-{self.server.version}"'
        self.answer()


class Integrations(unittest.TestCase):
    def test_rest_round_trip_and_stale_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            server=ThreadingHTTPServer(('127.0.0.1',0),ConditionalJSON)
            server.tag='"null_etag"'
            server.data=None
            server.version=0
            threading.Thread(target=server.serve_forever,daemon=True).start()
            settings={'FIREBASE_DATABASE_EMULATOR_HOST':'127.0.0.1:'+str(server.server_port)}
            app=create_app(root,settings)
            ext=app.extensions
            try:
                borrower=Client(app).login('user')
                payload=dict(category='Home',months=24,amount=450000,income=65000,
                             employment='Test employer',ifsc='DEMO0000001')
                lender_info=Client(app).register(id='home1',role='lender',category='Home',name='Test Home Lender')
                admin=Client(app).login('admin')
                admin.post('admin',id='home1',status='Approved')
                lid=borrower.post('apply',201,**payload)['loan']
                path=f'loans/{lid}/'
                lender=Client(app).login('home1',lender_info['password'])
                lender.post(path+'offer',bps=885,terms='Monthly test',reason='Demo profile')
                offer=borrower.dashboard()['loans'][0]['offers'][0]
                borrower.post(path+'accept',offer=offer['id'])
                lender.post(path+'disburse')
                borrower.post(path+'repay',amount=1500)
                self.assertTrue(borrower.post('verify')['ok'])
                self.assertEqual(server.data['loans']['k1']['paid'],1500)
                with ext['store'].lock:
                    other=Store(root,settings)
                    first=other.begin()
                    stale=other.begin()
                    first.add('attempts',bucket='test',stamp=1)
                    first.commit()
                    stale.add('attempts',bucket='old',stamp=2)
                    with self.assertRaises(Conflict):
                        stale.commit()
                    self.assertTrue(ext['chain'].verify(other.begin())['ok'])
                    self.assertEqual(len(other.begin().rows('users',role='borrower')),1)
            finally:
                ext['stop'].set()
                ext['wake'].set()
                ext['worker'].join(10)
                for node in ext['vault'].peers+[ext['mail'].server,server]:
                    node.shutdown()
                    node.server_close()

    def test_google_credentials_and_url_validation(self):
        env={'FIREBASE_DATABASE_URL':'https://demo-test-default-rtdb.asia-southeast1.firebasedatabase.app'}
        with self.assertRaises(Unavailable):
            Firebase({})
        with patch('google.oauth2.service_account.Credentials.from_service_account_file',return_value=MagicMock()):
            private={'GOOGLE_APPLICATION_CREDENTIALS':'fake-path.json'}
            backend=Firebase({**env,**private})
            self.assertEqual(backend.url,env['FIREBASE_DATABASE_URL']+'/lendwell/v2.json')
            with self.assertRaises(Unavailable):
                Firebase(private)
            with patch.object(backend.http,'get') as get:
                get.return_value.__enter__.return_value.status_code=200
                with self.assertRaises(Unavailable):
                    backend.check_privacy()
                get.return_value.__enter__.return_value.status_code=401
                backend.check_privacy()
            with patch.object(backend.http,'request') as req:
                req.return_value.status_code=200
                req.return_value.headers={'ETag':'"null_etag"'}
                backend.read()
                backend.credentials.before_request.assert_called_once()
                self.assertEqual(req.call_args.args[1],env['FIREBASE_DATABASE_URL']+'/lendwell/v2.json')
                self.assertFalse(req.call_args.kwargs['allow_redirects'])
        with self.assertRaises(ValueError):
            Firebase({'FIREBASE_DATABASE_URL':'https://wrong.example.com'})

    def test_setup_keeps_private_mail_settings_separate(self):
        import configure
        from dotenv import dotenv_values
        with tempfile.TemporaryDirectory() as d, patch.object(configure,'BASE',Path(d)):
            target=Path(d)/'runtime'/'mail.env'
            with patch('configure.prompt',side_effect=['login','sender@example.test']), \
                 patch('configure.getpass.getpass',return_value='placeholder'), \
                 patch('check_setup.smtplib.SMTP',side_effect=OSError()), \
                 self.assertRaises(SystemExit):
                configure.setup_email()
            self.assertFalse(target.exists())
            replies=['login','sender@example.test','operator@example.test','first@example.test',
                     'operator@example.test','home2','lender@example.test','']
            with patch('configure.prompt',side_effect=replies), \
                 patch('configure.getpass.getpass',return_value='placeholder'), \
                 patch('check_setup.smtplib.SMTP') as smtp, patch('builtins.print'):
                configure.setup_email()
                self.assertFalse(smtp.return_value.__enter__.return_value.send_message.called)
            settings=dotenv_values(target)
            self.assertEqual(settings['OTP_TRANSPORT'],'brevo')
            self.assertEqual(settings['OTP_TO_HOME2'],'lender@example.test')
            self.assertEqual(settings['OTP_TO_USER'],'first@example.test')
            self.assertEqual(settings['OTP_TO_ADMIN'],settings['OTP_TO_LENDER'])

    def test_email_check_is_private_and_database_independent(self):
        import check_setup
        env=dict(OTP_TRANSPORT='brevo',BREVO_SMTP_LOGIN='test-account',BREVO_SMTP_KEY='dummy',
                 BREVO_SENDER='sender@example.test',OTP_TO_ADMIN='operator@example.test',
                 OTP_TO_USER='borrower@example.test',OTP_TO_LENDER='operator@example.test')
        with patch('check_setup.config',return_value=env), patch('check_setup.Store') as store, \
             patch('check_setup.smtplib.SMTP') as smtp, patch('builtins.print') as output:
            self.assertTrue(check_setup.check_email_only())
            relay=smtp.return_value.__enter__.return_value
            relay.login.assert_called_once_with('test-account','dummy')
            relay.send_message.assert_not_called()
            store.assert_not_called()
            self.assertNotIn('@example.test',str(output.call_args_list))
            self.assertNotIn('dummy',str(output.call_args_list))
            self.assertIn('share an inbox',str(output.call_args_list))
            smtp.side_effect=PermissionError()
            self.assertFalse(check_setup.check_email_only())

    def test_key_replacement_preserves_existing_routes(self):
        import configure
        from dotenv import dotenv_values
        with tempfile.TemporaryDirectory() as d, patch.object(configure,'BASE',Path(d)):
            target=Path(d)/'runtime'/'mail.env'
            values=dict(OTP_TRANSPORT='brevo',BREVO_SMTP_LOGIN='test-account',
                        BREVO_SMTP_KEY='original',BREVO_SENDER='sender@example.test',
                        OTP_TO_ADMIN='operator@example.test',OTP_TO_EXTRA='extra@example.test')
            configure.save(target,values)
            before=target.read_bytes()
            with patch('configure.getpass.getpass',return_value='replacement'), \
                 patch('configure.check_relay',return_value=False),self.assertRaises(SystemExit):
                configure.rotate_smtp_key()
            self.assertEqual(target.read_bytes(),before)
            with patch('configure.getpass.getpass',return_value='replacement'), \
                 patch('check_setup.smtplib.SMTP') as smtp,patch('builtins.print'):
                configure.rotate_smtp_key()
                relay=smtp.return_value.__enter__.return_value
                relay.login.assert_called_once_with('test-account','replacement')
                relay.send_message.assert_not_called()
            self.assertEqual(dict(dotenv_values(target)),dict(values,BREVO_SMTP_KEY='replacement'))

    def test_brevo_transport_and_private_routing(self):
        env=dict(OTP_TRANSPORT='brevo',BREVO_SMTP_LOGIN='test-smtp-login',BREVO_SMTP_KEY='test-credential',
                 BREVO_SENDER='from@example.test',OTP_TO_ADMIN='operator@example.test',
                 OTP_TO_USER='borrower@example.test',OTP_TO_LENDER='operator@example.test')
        with tempfile.TemporaryDirectory() as folder:
            sender=Codes(Path(folder),env,MagicMock())
            self.assertEqual(sender.address('unknown','fallback@example.test','register'),'fallback@example.test')
            self.assertEqual(sender.address('user','verified@example.test','login',True),'verified@example.test')
            for uid,purpose,language in [('admin','activate','en'),('lender','login','te'),('user','register','en')]:
                with patch('otp.smtplib.SMTP') as smtp:
                    address=sender.address(uid,'ignored@example.test')
                    sender.send(address,'001234',purpose,language)
                    smtp.assert_called_once_with('smtp-relay.brevo.com',587,timeout=12)
                    conn=smtp.return_value.__enter__.return_value
                    self.assertEqual([m[0] for m in conn.method_calls],
                                     ['ehlo','starttls','ehlo','login','send_message'])
                    conn.login.assert_called_once_with(env['BREVO_SMTP_LOGIN'],env['BREVO_SMTP_KEY'])
                    msg=conn.send_message.call_args.args[0]
                    self.assertEqual(str(msg['To']),env['OTP_TO_'+uid.upper()])
                    self.assertIn('001234',msg.get_content())
                    self.assertNotIn('test-credential',msg.get_content())
                    self.assertEqual('ధృవీకరణ' in str(msg['Subject']),language=='te')


if __name__=='__main__':
    unittest.main(verbosity=2)
