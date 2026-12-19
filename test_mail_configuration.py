"""A changed private relay/invitation configuration must never send stale OTPs."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app
from test_workflow import Client


class MailConfiguration(unittest.TestCase):
    def test_live_configuration_change_fails_closed(self):
        original={'DATABASE_MODE':'offline','OTP_TRANSPORT':'local'}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            with patch('app.location',return_value=root),patch('app.config',return_value=original) as config:
                app=create_app(settings=original)
                ext=app.extensions
                try:
                    client=Client(app)
                    self.assertTrue(client.c.get('/api/health').json['mailConfigCurrent'])
                    config.return_value={**original,'OTP_TO_USER':'changed@example.test'}
                    self.assertFalse(client.c.get('/api/health').json['mailConfigCurrent'])
                    with patch.object(ext['codes'],'send') as send:
                        result=client.post('login',503,id='user',password='User123!')
                        self.assertIn('Restart',result['error'])
                        send.assert_not_called()
                    self.assertFalse(ext['store'].begin().rows('challenges'))
                    config.return_value=original
                    self.assertTrue(client.c.get('/api/health').json['mailConfigCurrent'])
                    (root/'demo_invites.json').write_text('invalid',encoding='utf-8')
                    self.assertFalse(client.c.get('/api/health').json['mailConfigCurrent'])
                finally:
                    ext['stop'].set();ext['wake'].set();ext['worker'].join(10)
                    for node in [*ext['vault'].peers,ext['mail'].server]:
                        node.shutdown();node.server_close()
