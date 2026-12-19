"""Provision the three simple demo accounts after a fresh installation."""
from bank import preset
from risk import TYPES
from database import atomic_file
import finance


def provision(book,root):
    credentials={}
    def invite(uid,role,pwd,profile,category=None):
        credentials[uid]=pwd
        book.enroll(uid,pwd,role,profile,category,approved=True,activated=False)

    invite('admin','admin','Admin123!',dict(name='Platform Admin',email='admin@example.test'))
    invite('user','borrower','User123!',preset('indhu'))
    invite('lender','lender','Lender123!',
           dict(name='Demo Personal Lender',email='lender@example.test',category='Personal'),'Personal')
    finance.seed_accounts(book.db)
    for uid in ('user','lender'):
        user=book.db.get('users',uid)
        account=finance.existing_account(user)
        book.db.put('bank_accounts',account['account_number'],account)
        user.update(account_number=account['account_number'],bank_id=account['bank_id'])
    for cat in TYPES:
        book.db.put('products',cat,dict(category=cat,enabled=1))
    atomic_file(root/'admin.txt',('admin\n'+credentials.pop('admin')+'\n').encode())
    atomic_file(root/'accounts.txt',''.join(f'{k}  {v}\n' for k,v in credentials.items()).encode())
