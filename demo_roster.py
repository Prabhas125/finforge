"""Local operator-managed invitations for the five-role demonstration.

Invitations contain password hashes, not active accounts. The normal public
OTP verification flow creates the invited account, followed by lender approval.
"""
import json
import secrets
from pathlib import Path

from werkzeug.security import check_password_hash,generate_password_hash
from dotenv import dotenv_values
from database import atomic_file,config,location,Store,BASE
from ledger import Chain,digest,canonical
from otp import mailbox
from configure import save
import finance


def load_invites(root):
    path=Path(root)/'demo_invites.json'
    if not path.exists():
        return {}
    data=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or any(not isinstance(row,dict) or row.get('id')!=uid or not mailbox(row.get('email'))
                                       or not isinstance(row.get('password_hash'),str) for uid,row in data.items()):
        raise ValueError('Invalid private demo invitations configuration.')
    return data


def binding(invite):
    return digest(invite)


def configure_roster(addresses):
    """Configure exactly five distinct operator-authorized test inboxes, without sending mail."""
    addresses=[x.strip().lower() for x in addresses]
    if len(addresses)!=5 or len(set(addresses))!=5 or not all(mailbox(x) for x in addresses):
        raise ValueError('Enter five distinct valid email addresses.')
    env=config();root=location(env);db=Store(root,env).begin()
    if env.get('OTP_TRANSPORT')!='brevo' or not Chain(root).verify(db)['ok']:
        raise ValueError('Configure Brevo and verify the existing ledger before assigning the demonstration roster.')
    uids=('user','lender','admin','business','bank')
    roster=dict(zip(uids,addresses))
    current={u['id']:u for u in db.rows('users')}
    for uid,email in roster.items():
        if any(row['email'].lower()==email and row['id']!=uid for row in current.values()):
            raise ValueError(f'The address assigned to {uid} already belongs to another account.')
    passwords={'user':'User123!','lender':'Lender123!','admin':'Admin123!'}
    for uid,pwd in passwords.items():
        row=current.get(uid)
        if not row or not check_password_hash(row['password'],pwd):
            raise ValueError(f'The existing {uid} credential differs. Do not reset it automatically.')
        profile=finance.profile(row)
        if (profile.get('email_verified') or profile.get('modern')) and row['email'].lower()!=roster[uid]:
            raise ValueError(f'{uid} already has a verified email. Use an authorized email-change workflow.')
    invites=load_invites(root)
    for uid,email in (('business',roster['business']),('bank',roster['bank'])):
        if uid in current:
            raise ValueError(f'{uid} is already registered. Its credentials will not be overwritten.')
        if uid in invites and invites[uid]['email']!=email:
            raise ValueError(f'{uid} already has a different invitation. Review it before replacement.')
        if any(v['email']==email and k!=uid for k,v in invites.items()):
            raise ValueError(f'The address assigned to {uid} already has a different invitation.')
    # Preserve the relay credentials and every other setting. The rebinding
    # flags only allow a verified OTP to change each legacy signed contact.
    target=BASE/'runtime'/'mail.env'
    if not target.is_file():
        raise ValueError('Private Brevo configuration file is missing.')
    values=dict(dotenv_values(target,interpolate=False))
    for uid in ('user','lender','admin'):
        values['OTP_TO_'+uid.upper()]=roster[uid]
        values['OTP_BIND_'+uid.upper()]='1'
    old_sheet=root/'demo_logins.json'
    saved=json.loads(old_sheet.read_text(encoding='utf-8')) if old_sheet.is_file() else {}
    for uid,role,name,typ,label in [('business','both','Demo Business','Business','BizDemo'),
                                    ('bank','lender','Demo Bank','Bank','BankDemo')]:
        prior=saved.get(uid,{}).get('password')
        if uid in invites:
            if not prior or not check_password_hash(invites[uid]['password_hash'],prior):
                raise ValueError(f'The existing invitation credentials for {uid} are unavailable; no reset performed.')
            password=prior
        else:
            password=label+'!'+secrets.token_hex(3).upper()
            invites[uid]=dict(id=uid,email=roster[uid],name=name,kind='Business',lender_type=typ,role=role,
                              phone='DEMO-555-2001' if uid=='business' else 'DEMO-555-3001',
                              business_type='Demo trading' if uid=='business' else 'Demo financial institution',
                              password_hash=generate_password_hash(password))
        passwords[uid]=password
    sheet={uid:dict(email=roster[uid],password=passwords[uid]) for uid in uids}
    atomic_file(root/'demo_invites.json',canonical(invites).encode())
    atomic_file(old_sheet,json.dumps(sheet,indent=2).encode())
    save(target,values)
    return sheet


if __name__=='__main__':
    print('Enter authorized demo inboxes. No live email will be sent by setup.')
    emails=[input(f'{label} email: ') for label in ('Borrower','Lender','Administrator','Business','Bank')]
    configure_roster(emails)
    print('Saved private demo credentials in runtime/<database mode>/demo_logins.json. Restart Lendwell.')
