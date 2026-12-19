"""Isolated API tests for finance, contracts and the Gemini context boundary."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from google.genai import errors

from app import create_app
from assistant_chat import emi, extract_emi
from finance import LENDER_FIELDS
from lending_ai import FEATURES, trained
from test_workflow import Client


class LendingUpgrade(unittest.TestCase):
    settings={'DATABASE_MODE':'offline','GEMINI_API_KEY':'test-provider-key'}

    @classmethod
    def setUpClass(cls):
        cls.folder=tempfile.TemporaryDirectory()
        cls.app=create_app(Path(cls.folder.name),cls.settings)

    @classmethod
    def tearDownClass(cls):
        ext=cls.app.extensions
        ext['stop'].set()
        ext['wake'].set()
        ext['worker'].join(5)
        for node in [*ext['vault'].peers,ext['mail'].server]:
            if node:
                node.shutdown()
                node.server_close()
        cls.folder.cleanup()

    def enroll(self,uid,role,kind,typ):
        password='SyntheticDemo!123'
        client=Client(self.app)
        client.register(id=uid,role=role,kind=kind,lender_type=typ,name='Demo '+uid,
                        email=uid+'@example.test',phone='DEMO-555-4321',identity=('ID' if kind=='Individual' else 'ORG')+'-DEMO-'+uid.upper(),
                        password=password,business_type='Demo trading')
        if role in ('lender','both'):
            Client(self.app).login('admin').post('admin',id=uid,status='Approved')
        return client.login(uid,password)

    def lifecycle(self, borrower, lender, category):
        request=dict(category=category,amount=120000,months=18,employment='Demo operations',
                     ifsc='DEMO0000001',attachment='DEMO: Synthetic financial statement',preferred_bps=1100)
        lenders=borrower.post('matches',**request)
        uid=lender.dashboard()['me']['id']
        self.assertTrue(any(item['id']==uid and item['assessment']['funds_available'] for item in lenders['matches']))
        created=borrower.post('apply',201,**request)
        prefix=f"loans/{created['loan']}/"
        lender.post(prefix+'disburse',409)
        lender.post(prefix+'offer',bps=950,terms='Monthly instalments',reason='Synthetic profile review')
        row=next(l for l in borrower.dashboard()['loans'] if l['id']==created['loan'])
        offer=row['offers'][0]
        self.assertIn('overall_risk_score',offer['assessment'])
        borrower.post('assessments/transaction',loan=row['id'],offer=offer['id'])
        borrower.post(prefix+'accept',offer=offer['id'])
        lender.post(prefix+'disburse')
        lender.post(prefix+'disburse',409)
        borrower.post(prefix+'repay',409,amount=200000)
        borrower.post(prefix+'repay',amount=7000)
        dash=borrower.dashboard()
        self.assertEqual(next(l for l in dash['loans'] if l['id']==row['id'])['paid'],7000)
        agreement=next(d for d in dash['docs'] if d['loan']==row['id'] and d['name']=='Loan agreement')
        self.assertEqual(borrower.post('documents/'+str(agreement['id']))['cid'],agreement['cid'])
        self.assertTrue(borrower.post('verify')['ok'])
        self.assertFalse(borrower.post('verify',tamper=True)['ok'])
        return row['id']

    def test_models_have_held_out_metrics(self):
        for kind in FEATURES:
            _,_,metrics=trained(kind)
            self.assertEqual(metrics['test'],1050)
            self.assertGreater(metrics['roc_auc'],.65,kind)

    def test_individual_and_business_loans(self):
        person=self.enroll('demoperson','both','Individual','Individual')
        bank=self.enroll('demobank','lender','Business','Bank')
        bank.post('finance/lender',**LENDER_FIELDS)
        self.assertEqual(bank.post('assessments/lender')['assessment']['lender_type'],'Bank')
        person.post('finance/lender',**LENDER_FIELDS)
        self.lifecycle(person,bank,'Personal')

        company=self.enroll('democo','both','Business','Business')
        partner=self.enroll('demopartner','both','Business','Business')
        partner.post('finance/lender',**LENDER_FIELDS)
        result=company.post('assessments/business',amount=120000,months=18,category='Business')
        self.assertEqual(result['assessment']['version'],'business-rf-v1')
        lid=self.lifecycle(company,partner,'Business')
        self.assertTrue(any(d['loan']==lid and d['name']=='Business financial statement' for d in company.dashboard()['docs']))
        partner.post('finance/lender',400,**dict(LENDER_FIELDS,capital=0))
        outsider=Client(self.app).login('user')
        self.assertFalse(any(l['id']==lid for l in outsider.dashboard()['loans']))
        outsider.post(f'loans/{lid}/repay',403,amount=100)
        company.post('assessments/transaction',403,loan=lid,offer=999999)
        sdk=MagicMock()
        generate=sdk.return_value.__enter__.return_value.models.generate_content
        generate.return_value=SimpleNamespace(text='Synthetic test reply.')
        with patch('assistant_chat.genai.Client',sdk):
            company.post('chatbot/message',message='Explain my business risk assessment.')
            self.assertIn('"kind": "Business"',generate.call_args.kwargs['contents'])
            self.assertIn('current_demo_assessment',generate.call_args.kwargs['contents'])
            self.assertNotIn('ACCT-DEMO-',generate.call_args.kwargs['contents'])
            bank.post('chatbot/message',message='How much can I lend?')
            self.assertIn('my_lending',generate.call_args.kwargs['contents'])
            self.assertNotIn('current_demo_assessment',generate.call_args.kwargs['contents'])

    def test_registration_account_link_and_model_inputs(self):
        import finance
        c=Client(self.app)
        fields=c.registration_fields(id='accountlink',role='both')
        number=fields['account_number']
        self.assertEqual(c.c.get('/api/bank-id',query_string={'account_number':number}).json,
                         {'bank_id':'BANK-DEMO-RETAIL'})
        c.post('register',400,**dict(fields,bank_id='BANK-DEMO-FORGED'))
        c.post('register',400,**dict(fields,account_number='ACCT-DEMO-UNKNOWN'))
        c.register(**fields)
        c.post('register',409,**dict(fields,id='duplicatebank',email='duplicate@example.test'))
        Client(self.app).login('admin').post('admin',id=fields['id'],status='Approved')
        c.login(fields['id'],fields['password'])
        bank=c.c.get('/api/finance/profile?account_number=ACCT-DEMO-LENDER').json['bank']
        self.assertEqual(bank['account_number'],number)
        self.assertEqual(bank['bank_id'],'BANK-DEMO-RETAIL')
        c.post('finance/bank',403,account_number='ACCT-DEMO-LENDER',income=99999999)
        with patch('finance.assess',wraps=finance.assess) as model:
            c.post('assessments/borrower',category='Personal',amount=100000,months=12,
                   account_number='ACCT-DEMO-LENDER',income=99999999)
            self.assertEqual(model.call_args.args[0],'borrower')
            self.assertEqual(model.call_args.args[1]['income'],bank['income'])
            c.post('assessments/lender',account_number='ACCT-DEMO-LENDER',available=99999999)
            self.assertEqual(model.call_args.args[0],'lender')
            self.assertEqual(model.call_args.args[1]['available'],bank['capital']-bank['active_lending_amount'])
        history=c.c.get('/api/finance/profile').json['history']
        self.assertTrue(all(row['account_number']==number for row in history))
        self.assertTrue(c.post('verify')['ok'])

    def test_chat_privacy_and_memory(self):
        c=Client(self.app).login('user')
        self.assertEqual(Client(self.app).post('chatbot/message',401,message='My score?')['error'],'Please log in again.')
        client=MagicMock()
        generate=client.return_value.__enter__.return_value.models.generate_content
        generate.return_value=SimpleNamespace(text='An explanatory response from the test double.')
        with patch('assistant_chat.genai.Client',client):
            out=c.post('chatbot/message',message='What is my credit score? password: FakeSecret other@example.test')
            self.assertEqual(out['source'],'gemini')
            prompt=generate.call_args.kwargs['contents']
            for forbidden in ('FakeSecret','other@example.test','test-provider-key','@example.test','issuer.key'):
                self.assertNotIn(forbidden,prompt)
            self.assertIn('current_demo_assessment',prompt)
            c.post('chatbot/message',message='Why?')
            self.assertIn('What is my credit score?',generate.call_args.kwargs['contents'])
            c.post('chatbot/clear')
            c.post('chatbot/message',message='Calculate EMI if I borrow ₹100000 at 12% for 12 months.')
            self.assertNotIn('What is my credit score?',generate.call_args.kwargs['contents'])
            generate.side_effect=errors.ClientError(429,{'error':{'message':'quota'}})
            c.post('chatbot/message',429,message='Help again')
            generate.side_effect=errors.ClientError(403,{'error':{'message':'invalid key'}})
            c.post('chatbot/message',503,message='Help again')

    def test_emi(self):
        expected=emi(100000,1200,12)
        self.assertEqual(expected['monthly_emi'],8884.88)
        self.assertEqual(emi(120000,0,12)['monthly_emi'],10000)
        self.assertEqual(extract_emi('EMI if I borrow ₹100000 at 12% for 12 months'),expected)

    def test_guest_support_does_not_load_account_data(self):
        guest=Client(self.app)
        with patch.object(self.app.extensions['store'],'begin',side_effect=AssertionError('Guest DB read')), \
                patch('app.Assistant.answer',return_value={'success':True,'reply':'Support reply'}) as answer:
            guest.post('chatbot/support',message='My OTP did not arrive. What is user’s credit score?')
            self.assertEqual(answer.call_args.args[3],{'support_only':True,'simulated':True})
            self.assertTrue(answer.call_args.args[1].startswith('guest:'))
            first_token=answer.call_args.args[1]
            guest.post('chatbot/support',message='How do I request a new code?')
            self.assertEqual(answer.call_args.args[1],first_token)
            guest.post('chatbot/support/clear')


if __name__=='__main__':
    unittest.main()
