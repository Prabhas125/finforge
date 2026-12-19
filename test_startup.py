"""Loopback-only tests with an isolated store, synthetic users and no external mail."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event,Thread
from unittest import TestCase
from unittest.mock import patch,Mock
import smtplib

from werkzeug.serving import make_server

from app import create_app
from database import Unavailable
from launch import configured_port,confirm_ready,running_instance,serve
from test_workflow import Client


class Startup(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory()
        cls.app=create_app(Path(cls.tmp.name),{'DATABASE_MODE':'offline','OTP_TRANSPORT':'local'})
        cls.server=make_server('127.0.0.1',0,cls.app,threaded=True)
        cls.thread=Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(3)
        cls.server.server_close()
        ext=cls.app.extensions
        ext['stop'].set()
        ext['wake'].set()
        ext['worker'].join(5)
        for node in [*ext['vault'].peers,ext['mail'].server]:
            node.shutdown()
            node.server_close()
        cls.tmp.cleanup()

    def test_default_and_overrides(self):
        for env in ({},{'PORT':''},{'PORT':'  '}):
            self.assertEqual(configured_port(env),5051)
        self.assertEqual(configured_port({'PORT':'5061'}),5061)
        for port in ('0','90000','other'):
            with self.assertRaises(ValueError):
                configured_port({'PORT':port})

    def test_readiness_and_reopen(self):
        port=self.server.server_port
        self.assertTrue(running_instance(port))
        self.assertEqual(self.app.test_client().get('/api/health').json,
                         {'service':'lendwell','ready':True,'mailConfigCurrent':True})
        url=f'http://127.0.0.1:{port}/'
        with patch('launch.webbrowser.open') as browser,patch('launch.config',return_value={'PORT':port}):
            confirm_ready(self.server,url,True,Event())
            browser.assert_called_once_with(url)
            factory=Mock()
            serve(factory)
            factory.assert_not_called()
            self.assertEqual(browser.call_count,2)

    def test_readiness_fails_without_database(self):
        with patch.object(self.app.extensions['store'],'begin',side_effect=Unavailable('private')):
            response=self.app.test_client().get('/api/health')
            self.assertEqual(response.status_code,503)
            self.assertEqual(response.json,{'service':'lendwell','ready':False,'mailConfigCurrent':True})
        failed=Event()
        with patch('launch.running_instance',return_value=False),patch('launch.webbrowser.open') as browser:
            mock_server=Mock()
            confirm_ready(mock_server,'unused',True,failed)
            mock_server.shutdown.assert_not_called()
            self.assertTrue(failed.is_set())
            browser.assert_not_called()

    def test_launch_remains_reachable_after_inconclusive_probe(self):
        # Use the isolated synthetic application and a real loopback listener.
        # A missed self-probe must not cause the browser's connection refusal.
        server=make_server('127.0.0.1',0,self.app,threaded=True)
        finished_probe=Event()
        def inconclusive(*args,**kwargs):
            if kwargs.get('timeout')==15:
                finished_probe.set()
            return None
        with patch('launch.config',return_value={'PORT':server.server_port}), \
                patch('launch.make_server',return_value=server), \
                patch('launch.running_instance',side_effect=inconclusive), \
                patch('launch.webbrowser.open') as browser:
            worker=Thread(target=serve,args=(Mock(return_value=self.app),False),daemon=True)
            worker.start()
            try:
                self.assertTrue(finished_probe.wait(5))
                self.assertTrue(running_instance(server.server_port))
                self.assertTrue(worker.is_alive())
                browser.assert_not_called()
            finally:
                if worker.is_alive():
                    server.shutdown()
                worker.join(5)
                server.server_close()

    def test_failed_smtp_never_creates_a_session(self):
        user=Client(self.app)
        for error,expected in [(PermissionError(),'cannot reach'),
                               (smtplib.SMTPAuthenticationError(535,b'secret'),'rejected the SMTP login'),
                               (smtplib.SMTPRecipientsRefused({}),'rejected the OTP recipient')]:
            with patch.object(self.app.extensions['mail'],'send',side_effect=error):
                result=user.post('login',503,id='user',password=user.password('user'))
            self.assertIn(expected,result['error'])
            self.assertNotIn('secret',result['error'])
            self.assertEqual(user.c.get('/api/dashboard').status_code,401)
        user.login('user')
        self.assertEqual(user.dashboard()['me']['role'],'borrower')
