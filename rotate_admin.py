"""Offline administrator credential rotation. Stop the server first."""
import secrets
from werkzeug.security import generate_password_hash
from database import Store,config,location,atomic_file
from ledger import Chain


if __name__=='__main__':
    settings=config()
    root=location(settings)
    db=Store(root,settings).begin()
    if db.empty or not (root/'issuer.key').exists():
        raise SystemExit('Start Lendwell first.')
    chain=Chain(root)
    if not chain.verify(db)['ok']:
        raise SystemExit('Integrity check failed.')
    pwd='Demo!'+secrets.token_urlsafe(18)
    db.get('users','admin')['password']=generate_password_hash(pwd)
    for table in ('sessions','challenges'):
        db.delete(table,lambda r:r['uid']=='admin')
    chain.append(db,'admin','Admin credential rotated offline')
    db.commit()
    chain.checkpoint(db)
    atomic_file(root/'admin.txt',('admin\n'+pwd+'\n').encode())
    print('New admin sign-in in',root/'admin.txt')
