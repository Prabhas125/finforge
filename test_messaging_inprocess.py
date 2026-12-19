"""Socket-free Flask/OTP/messaging tests using file-only encrypted peers and a mail double.

All data is synthetic and temporary. This deliberately tests the real Flask
routes, password hashing, OTP challenge records, transcript renderer, access
control and outbox while excluding even the loopback network services.
"""
import secrets
import sys
import unittest
from email.message import EmailMessage
from unittest.mock import patch

from network import cid,Vault
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class NoSocket:
    def shutdown(self): pass
    def server_close(self): pass


class MemoryVault(Vault):
    """Exercise the real encrypted CID/quorum logic with a file-only peer transport."""
    def __init__(self,root,key):
        self.cipher=AESGCM(key);self.peers=[]
        for i in range(1,4):
            peer=NoSocket();peer.root=root/f'peer-{i}';peer.root.mkdir(exist_ok=True);self.peers.append(peer)
    def call(self,node,key,body=None):
        path=node.root/key
        if body is not None:
            if cid(body)!=key:return None
            path.write_bytes(body);return b''
        return path.read_bytes() if path.is_file() else None


class FileMail:
    def __init__(self,root):
        self.folder=root/'mailbox';self.folder.mkdir(exist_ok=True);self.server=NoSocket()
    def send(self,address,message,subject=None,otp=False):
        msg=EmailMessage();msg['To']=address;msg['From']='test@example.test'
        msg['Subject']=subject or 'Lendwell test notification';msg.set_content(message)
        (self.folder/(secrets.token_hex(12)+'.eml')).write_bytes(msg.as_bytes())


def deny_network(event,args):
    if event in ('socket.connect','socket.bind','socket.getaddrinfo'):
        raise PermissionError('All network sockets are forbidden in socket-free tests.')


if __name__=='__main__':
    sys.addaudithook(deny_network)
    with patch('app.Vault',MemoryVault),patch('app.Mail',FileMail):
        names=sys.argv[1:] or ['test_messaging','test_otp_routes']
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
    raise SystemExit(0 if result.wasSuccessful() else 1)
