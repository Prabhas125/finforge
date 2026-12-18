"""Run offline with the server stopped. Revokes admin sessions and issues a demo secret."""
import secrets
import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash
from ledger import Chain

if __name__=='__main__':
    root=Path(__file__).parent/'runtime'
    if not (root/'lendwell.db').exists():
        raise SystemExit('Launch Lendwell first.')
    db=sqlite3.connect(root/'lendwell.db')
    db.row_factory=sqlite3.Row
    chain=Chain(root)
    pwd='Demo!'+secrets.token_urlsafe(18)
    with db:
        db.execute('BEGIN IMMEDIATE')
        if not chain.verify(db)['ok']:
            raise SystemExit('Integrity check failed.')
        db.execute("UPDATE users SET password=? WHERE id='admin'",(generate_password_hash(pwd),))
        db.execute("DELETE FROM sessions WHERE uid='admin'")
        chain.append(db,'admin','Admin credential rotated offline')
    chain.checkpoint(db)
    db.close()
    (root/'admin.txt').write_text('admin\n'+pwd+'\n')
    print('New demo password in runtime/admin.txt')
