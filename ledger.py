"""Single-authority signed blockchain. The materialized loan state is also committed."""
import hashlib
import json
import secrets
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False)


def digest(data):
    return hashlib.sha256(canonical(data).encode()).hexdigest()


def secret(path):
    if not path.exists():
        with path.open('xb') as f:
            f.write(secrets.token_bytes(32))
    return path.read_bytes()


def commitment(db,loan):
    obj = {}
    for table in ['loans','routes','offers','transfers','documents']:
        field = 'id' if table=='loans' else 'loan'
        obj[table] = db.rows(table,**{field:loan})
    return digest(obj)


class Chain:
    def __init__(self,root):
        self.key = Ed25519PrivateKey.from_private_bytes(secret(root/'issuer.key'))
        self.public = self.key.public_key()
        self.anchor = root/'head.json'

    def sign(self,obj):
        return self.key.sign(canonical(obj).encode()).hex()

    def valid(self,obj,sig):
        try:
            self.public.verify(bytes.fromhex(sig),canonical(obj).encode())
            return True
        except (InvalidSignature,ValueError,TypeError):
            return False

    def credential(self,uid,role,profile):
        claims = dict(subject=uid,role=role,issued=now(),issuer='Lendwell demo authority',
                      profileHash=digest(profile))
        return dict(claims=claims,signature=self.sign(claims),publicKey=self.public.public_bytes_raw().hex())

    def append(self,db,actor,event,loan=None,**details):
        last = db.get('blocks',len(db.data['blocks']))
        if loan:
            details['stateHash'] = commitment(db,loan)
        block = dict(height=last['height']+1 if last else 1,
                     previous=last['hash'] if last else '0'*64,
                     created=now(),actor=actor,loan=loan,event=event,payload=canonical(details))
        block['hash'] = digest(block)
        block['signature'] = self.sign(block['hash'])
        db.put('blocks',block['height'],block)
        return block['hash']

    def checkpoint(self,db):
        last=db.get('blocks',len(db.data['blocks']))
        head={k:last[k] for k in ('height','hash')} if last else None
        if head:
            tmp = self.anchor.with_suffix('.new')
            tmp.write_text(canonical([dict(head),self.sign(dict(head))]))
            tmp.replace(self.anchor)

    def verify(self,db,tamper=False):
        prev = '0'*64
        states = {}
        accounts = {}
        registration_docs = set()
        rows = db.rows('blocks')
        for index,row in enumerate(rows,1):
            block = dict(row)
            h,sig = block.pop('hash'),block.pop('signature')
            if tamper and index==max(1,len(rows)//2):
                block['event'] = 'Changed in memory'
            if (index!=block['height'] or block['previous']!=prev or
                    digest(block)!=h or not self.valid(h,sig)):
                return dict(ok=False,reason='Block signature or link mismatch',height=index)
            meta = json.loads(block['payload'])
            if block['event']=='Risk assessment reference':
                assessment=db.get('assessments',meta.get('assessment'))
                if not assessment or digest(dict(uid=assessment['uid'],kind=assessment['kind'],
                    loan=assessment.get('loan'),report=assessment['report']))!=meta.get('reportHash'):
                    return dict(ok=False,reason='Assessment evidence mismatch',height=index)
            if block['loan']:
                states[block['loan']] = meta['stateHash']
            elif block['event']=='Registered':
                accounts[block['actor']]=meta
            elif block['event']=='Account activated':
                accounts[block['actor']]['activated']=True
            elif block['event']=='Contact email verified':
                record=accounts.get(block['actor'])
                if not record or record.get('credential')!=meta.get('previousCredential') or not meta.get('credential'):
                    return dict(ok=False,reason='Contact credential history mismatch',height=index)
                record['credential']=meta['credential']
            elif block['event'] in ('Account approved','Account rejected','Account suspended'):
                accounts[meta['account']]['status']=block['event'].split()[1].title()
            elif block['event']=='Document stored':
                registration_docs.add((block['actor'],meta['cid'],meta['name']))
            prev = h
        if rows or self.anchor.exists():
            try:
                head,signature = json.loads(self.anchor.read_text())
                if head!=dict(height=len(rows),hash=prev) or not self.valid(head,signature):
                    raise ValueError()
            except (ValueError,OSError,TypeError):
                return dict(ok=False,reason='Signed chain head mismatch')
        for loan,expected in states.items():
            if commitment(db,loan)!=expected:
                return dict(ok=False,reason='Loan data mismatch',loan=loan)
        if set(states)!={row['id'] for row in db.rows('loans')}:
            return dict(ok=False,reason='Uncommitted loan data')
        if registration_docs!={(r['owner'],r['cid'],r['name']) for r in db.rows('documents',loan=None)}:
            return dict(ok=False,reason='Registration evidence mismatch')
        for user in db.rows('users'):
            meta=accounts.pop(user['id'],None)
            try:
                proof=json.loads(user['proof'])
                profile=json.loads(user['profile'])
                if (not meta or meta['credential']!=digest(proof) or proof['claims']['profileHash']!=digest(profile)
                        or user['name']!=profile['name'] or user['email']!=profile['email']
                        or any(user[k]!=meta[k] for k in ('status','category','role','activated'))):
                    raise ValueError()
            except (KeyError,ValueError,TypeError):
                return dict(ok=False,reason='Account commitment mismatch')
        if accounts:
            return dict(ok=False,reason='Account missing')
        return dict(ok=True,height=len(rows),head=prev,loans=len(states))
