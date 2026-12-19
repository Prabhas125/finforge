"""Exercise the borrower proof flow with disposable local keys, accounts and storage."""
import base64
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pymupdf

import document_qr as qr
from app import create_app
from ledger import Chain
from service import Problem
from test_workflow import Client


class ProofTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = TemporaryDirectory()
        cls.app = create_app(Path(cls.folder.name), {'DATABASE_MODE':'offline','OTP_TRANSPORT':'local'})
        cls.borrower = Client(cls.app).login('user')
        cls.lender = Client(cls.app).login('lender')
        cls.chain = cls.app.extensions['chain']
        cls.pdf = cls.borrower.post('proofs/sample')['pdf']
        cls.body = dict(category='Personal',amount=120000,months=18,
                        employment='Demo Studio',ifsc='DEMO0000001')

    @classmethod
    def tearDownClass(cls):
        ext = cls.app.extensions
        ext['stop'].set()
        ext['wake'].set()
        ext['worker'].join(5)
        for server in [*ext['vault'].peers,ext['mail'].server]:
            if server:
                server.shutdown()
                server.server_close()
        cls.folder.cleanup()

    def test_signed_upload_storage_and_recheck(self):
        receipt = self.borrower.post('proofs/verify',pdf=self.pdf)
        self.assertTrue(receipt['verified'])
        self.assertEqual(receipt['sha256'],qr.fingerprint(base64.b64decode(self.pdf)))
        result = self.borrower.post('apply',201,**self.body,attachment={'pdf':self.pdf})
        dash = self.borrower.dashboard()
        doc = next(d for d in dash['docs'] if d['loan']==result['loan'] and d['name']==qr.DOCUMENT_NAME)
        self.assertTrue(any(b['event']=='Demo QR proof verified' and receipt['sha256'] in b['payload']
                            for b in dash['blocks']))
        for client in (self.borrower,self.lender):
            opened = client.post('documents/'+str(doc['id']))
            self.assertEqual(opened['pdf'],self.pdf)
            self.assertEqual(opened['proof'],receipt)
        self.assertTrue(self.borrower.post('verify')['ok'])

    def test_tampering_and_fake_success_cannot_submit(self):
        changed = self.borrower.post('proofs/sample',altered=True)['pdf']
        before = len(self.borrower.dashboard()['loans'])
        self.assertIn('Signature mismatch',self.borrower.post('proofs/verify',400,pdf=changed)['error'])
        self.borrower.post('apply',400,**self.body,attachment={'pdf':changed})
        self.borrower.post('apply',400,**self.body,attachment={'pdf':changed,'verified':True})
        self.assertEqual(len(self.borrower.dashboard()['loans']),before)
        raw = base64.b64decode(self.pdf)
        for content in (b'%PDF-1.7\n%%EOF',raw+b'edited',raw.replace(b'%PDF-',b'%PXX-')):
            self.borrower.post('proofs/verify',400,pdf=base64.b64encode(content).decode())
        for invalid in ('?',None,{},'', 'a'*134000):
            self.borrower.post('proofs/verify',400,pdf=invalid)

    def test_unreadable_qr_with_valid_issuer_signature(self):
        with pymupdf.open() as doc:
            doc.new_page(width=540,height=670)
            raw=doc.tobytes()
        blank=qr._seal(raw,self.chain.sign(qr.signature_input(raw)))
        self.assertIn('unreadable',self.borrower.post('proofs/verify',400,pdf=blank)['error'])

    def test_access_and_binding(self):
        Client(self.app).post('proofs/sample',401)
        self.lender.post('proofs/sample',403)
        self.lender.post('proofs/verify',403,pdf=self.pdf)
        self.assertEqual(self.borrower.c.post('/api/proofs/verify',json={'pdf':self.pdf},
                         headers={'X-Lendwell':'demo'}).status_code,403)
        for uid,kind in [('another','Individual'),('user','Business')]:
            with self.assertRaisesRegex(Problem,'does not match'):
                qr.verify(self.chain,uid,kind,self.pdf)
        with TemporaryDirectory() as folder:
            foreign = qr.issue(Chain(Path(folder)),'user','Individual')
            self.borrower.post('proofs/verify',400,pdf=foreign)
        company = qr.issue(self.chain,'samplebusiness','Business')
        self.assertTrue(qr.verify(self.chain,'samplebusiness','Business',company)['verified'])
