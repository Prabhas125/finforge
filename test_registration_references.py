"""Registration reference validation; no HTTP server, database writes or SMTP."""
import tempfile
import unittest
from pathlib import Path

from database import Store
from finance import normalize_registration_references,seed_accounts
from service import Book,Problem


class RegistrationReferences(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db=Store(Path(self.temp.name),{'DATABASE_MODE':'offline'}).begin()
        seed_accounts(self.db)
        self.book=Book(self.db,None,None,None)
        self.payload=dict(id='companydemo',name='Synthetic Campus',email='campus@example.test',
                          phone='DEMO-555-1222',kind='Business',lender_type='Business',role='both',business_type='Education')

    def test_account_number_pasted_into_company_field(self):
        data=normalize_registration_references(dict(self.payload,identity=' acct-demo-2002 '))
        uid,role,profile,category,account=self.book.registration(data)
        self.assertEqual(data['account_number'],'ACCT-DEMO-2002')
        self.assertEqual(account['account_number'],'ACCT-DEMO-2002')
        self.assertTrue(profile['identity'].startswith('ORG-DEMO-'))
        self.assertTrue(profile['dual'])
        self.assertEqual((role,category),('borrower','Business'))
        self.assertIsNone(self.db.get('users',uid))

    def test_blank_optional_fields_use_generated_references(self):
        uid,_,profile,_,account=self.book.registration(dict(self.payload,identity='  ',account_number='  '))
        self.assertTrue(profile['identity'].startswith('ORG-DEMO-'))
        self.assertTrue(account['account_number'].startswith('ACCT-DEMO-'))
        self.assertIsNone(self.db.get('bank_accounts',account['account_number']))
        self.assertIsNone(self.db.get('users',uid))

    def test_conflicting_or_wrong_type_references_are_rejected(self):
        for fields in [dict(identity='ACCT-DEMO-2002',account_number='ACCT-DEMO-2003'),
                       dict(identity='ACCT-DEMO-1002'),dict(account_number='not-a-demo-reference')]:
            with self.assertRaises(Problem):
                self.book.registration(dict(self.payload,**fields))
