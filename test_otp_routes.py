"""Private OTP route tests; no server, external network or real mailboxes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import configure
from dotenv import dotenv_values
from otp import Codes
from service import Problem


class OTPRoutes(TestCase):
    def test_authorize_business_without_changing_existing_routes(self):
        with TemporaryDirectory() as folder, patch.object(configure,'BASE',Path(folder)):
            root=Path(folder)
            target=root/'runtime'/'mail.env'
            original=dict(OTP_TRANSPORT='brevo',BREVO_SMTP_LOGIN='test-login',
                          BREVO_SMTP_KEY='test-key',BREVO_SENDER='sender@example.test',
                          OTP_TO_ADMIN='admin@example.test',OTP_TO_USER='user@example.test')
            configure.save(target,original)
            self.assertEqual(Codes(root,original,Mock()).address('company1','company@example.test','register'),'company@example.test')
            self.assertTrue(configure.authorize_otp_route('company1','company@example.test'))
            updated=dict(dotenv_values(target,interpolate=False))
            self.assertEqual(updated,dict(original,OTP_TO_COMPANY1='company@example.test'))
            codes=Codes(root,updated,Mock())
            self.assertEqual(codes.address('company1','company@example.test'),'company@example.test')
            self.assertEqual(codes.address('company1','different@example.test'),'company@example.test')
            self.assertEqual(codes.address('company1','different@example.test','register'),'different@example.test')
            self.assertEqual(codes.address('company1','different@example.test','login',True),'different@example.test')
            self.assertFalse(configure.authorize_otp_route('company1','company@example.test'))
            with self.assertRaises(SystemExit):
                configure.authorize_otp_route('company1','different@example.test')
            with self.assertRaises(SystemExit):
                configure.authorize_otp_route('admin','different@example.test')
            self.assertEqual(dict(dotenv_values(target,interpolate=False)),updated)
