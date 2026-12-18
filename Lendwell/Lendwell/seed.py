import secrets
from bank import identity
from risk import TYPES

DEMO = 'Demo!Lend26'


def seed(book,root,samples=True):
    if book.user('admin'):
        return
    # A unique, local first-run credential avoids a shared public admin password.
    pwd = 'Demo!'+secrets.token_urlsafe(16)
    (root/'admin.txt').write_text('admin\n'+pwd+'\n')
    book.enroll('admin',pwd,'admin',dict(name='Platform Admin',email='admin@example.test'))
    for cat in TYPES:
        book.db.execute('INSERT INTO products VALUES(?,1)',(cat,))
        for n,name in enumerate(['Willow','Cedar'],1):
            uid=cat.lower()+str(n)
            book.enroll(uid,DEMO,'lender',dict(name=f'{name} {cat} Finance',email=f'{uid}@example.test',category=cat),cat,True)
    book.enroll('borrower',DEMO,'borrower',identity(0))
    if not samples:
        return
    for n in range(1,5):
        book.enroll('demo'+str(n),DEMO,'borrower',identity(300+n))
    book.enroll('elmfinance',DEMO,'lender',dict(name='Elm Lending',email='elm@example.test',category='Gold'),'Gold')
    for category,owner,amount,months,stage in [
            ('Vehicle','borrower',360000,36,'active'),('Home','demo1',3400000,144,'review'),
            ('Business','demo2',850000,18,'rejected'),('Personal','demo3',80000,12,'review'),
            ('Education','borrower',250000,48,'offers'),('Gold','demo4',95000,10,'completed'),
            ('Personal','demo1',420000,24,'review'),('Personal','borrower',120000,18,'review')]:
        lid = book.apply(owner,dict(category=category,amount=amount,months=months,income=65000,
                                    employment='Demo studio',ifsc='DEMO0000001'))['loan']
        if stage=='review':
            continue
        for i in (1,2):
            lender=category.lower()+str(i)
            book.execute(book.user(lender),lid,'decline' if stage=='rejected' else 'offer',
                         dict(reason='Existing commitments' if stage=='rejected' else 'Reviewed income and repayment record',
                              bps=790+45*i,terms='Monthly instalments, no fees'))
        if stage in ['active','completed']:
            oid=book.one('SELECT id FROM offers WHERE loan=? ORDER BY id',lid)['id']
            book.execute(book.user(owner),lid,'accept',dict(offer=oid))
            book.execute(book.user(category.lower()+'1'),lid,'disburse',{})
            total=book.one('SELECT total FROM loans WHERE id=?',lid)['total']
            book.execute(book.user(owner),lid,'repay',dict(amount=total if stage=='completed' else round(total*.35)))
    book.db.execute('UPDATE notices SET seen=1 WHERE id NOT IN (SELECT max(id) FROM notices GROUP BY uid)')
