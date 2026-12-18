"""Verify a Lendwell audit export using an independently obtained issuer key."""
import argparse
import json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from ledger import canonical,digest


def verify(bundle,public_hex):
    try:
        if bundle['publicKey']!=public_hex:
            return False
        key=Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex))
        head=bundle['head']
        key.verify(bytes.fromhex(bundle['signature']),canonical(head).encode())
        prev='0'*64
        for height,item in enumerate(bundle['blocks'],1):
            row=dict(item)
            signed=row.pop('signature')
            h=row.pop('hash')
            if row['height']!=height or row['previous']!=prev or digest(row)!=h:
                return False
            key.verify(bytes.fromhex(signed),canonical(h).encode())
            prev=h
        return head==dict(height=len(bundle['blocks']),hash=prev)
    except (ValueError,KeyError,TypeError,InvalidSignature):
        return False


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('file',type=Path)
    parser.add_argument('public_key',help='Hex issuer key from a separately trusted profile')
    args=parser.parse_args()
    data=json.loads(args.file.read_text(encoding='utf8'))
    if not verify(data,args.public_key):
        raise SystemExit('Verification failed.')
    print('Verified signed chain:',data['head'])
