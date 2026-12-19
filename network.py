"""Local-only, independently addressed HTTP block stores and a non-relaying SMTP sink."""
import base64
import hashlib
import hmac
import os
import re
import secrets
import smtplib
import socketserver
import threading
from email.message import EmailMessage
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HOST = '127.0.0.1'


def cid(data):
    # CIDv1, raw codec, sha2-256 multihash. Content is encrypted BEFORE addressing.
    raw = bytes([1,0x55,0x12,32])+hashlib.sha256(data).digest()
    return 'b'+base64.b32encode(raw).decode().lower().rstrip('=')


def start(server):
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server


class Peer(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def serve(self,write):
        if not hmac.compare_digest(self.headers.get('Authorization',''),self.server.token):
            return self.send_error(403)
        if not re.fullmatch('/b[a-z2-7]{58}',self.path):
            return self.send_error(400)
        key = self.path[1:]
        path = self.server.root/key
        if write:
            n = int(self.headers.get('Content-Length',0))
            if not 0<n<500000:
                return self.send_error(413)
            body = self.rfile.read(n)
            if cid(body)!=key:
                return self.send_error(400)
            tmp = path.with_suffix('.'+secrets.token_hex(8))
            tmp.write_bytes(body)
            tmp.replace(path)
            body = b''
        elif path.is_file():
            body = path.read_bytes()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):
        self.serve(True)

    def do_GET(self):
        self.serve(False)


class Vault:
    def __init__(self,root,key):
        self.cipher = AESGCM(key)
        self.peers = []
        for n in range(3):
            node = ThreadingHTTPServer((HOST,0),Peer)
            node.root = root/f'peer-{n+1}'
            node.root.mkdir(exist_ok=True)
            node.token = secrets.token_urlsafe(32)
            self.peers.append(start(node))

    def call(self,node,key,body=None):
        conn = HTTPConnection(HOST,node.server_port,timeout=2)
        try:
            conn.request('GET' if body is None else 'PUT','/'+key,body,{'Authorization':node.token})
            res = conn.getresponse()
            data = res.read()
            if res.status==200:
                return data
        except (OSError,HTTPException):
            pass
        finally:
            conn.close()

    def put(self,clear):
        nonce = secrets.token_bytes(12)
        data = nonce+self.cipher.encrypt(nonce,clear,b'lendwell:1')
        key = cid(data)
        if sum(self.call(p,key,data) is not None for p in self.peers)<2:
            raise OSError('storage quorum unavailable')
        return key

    def get(self,key):
        found = []
        for i,p in enumerate(self.peers):
            data = self.call(p,key)
            if data and cid(data)==key:
                found.append(i+1)
                valid = data
        if not found:
            raise OSError('no valid copy')
        return self.cipher.decrypt(valid[:12],valid[12:],b'lendwell:1'),found


class MailSink(socketserver.StreamRequestHandler):
    """Small SMTP test receiver. No forwarding, credentials or network delivery."""
    def handle(self):
        self.connection.settimeout(4)
        def reply(message):
            self.wfile.write((message+'\r\n').encode())
        reply('220 localhost Lendwell test SMTP')
        while line:=self.rfile.readline(1024):
            verb = line[:4].upper()
            if verb==b'QUIT':
                return reply('221 bye')
            if verb==b'DATA':
                reply('354 end with dot')
                body = bytearray()
                while chunk:=self.rfile.readline(4096):
                    if chunk==b'.\r\n':
                        break
                    body.extend(chunk)
                    if len(body)>24000:
                        return reply('552 too large')
                (self.server.root/(secrets.token_hex(12)+'.eml')).write_bytes(body)
            elif verb not in (b'HELO',b'EHLO',b'MAIL',b'RCPT',b'RSET'):
                reply('502 unsupported')
                continue
            reply('250 OK')


class Mail:
    def __init__(self,root):
        self.server = None
        self.port = 0
        if not self.port:
            self.server = socketserver.ThreadingTCPServer((HOST,0),MailSink)
            self.server.root = root/'mailbox'
            self.server.root.mkdir(exist_ok=True)
            self.port = start(self.server).server_address[1]

    def send(self,address,message,subject=None,otp=False):
        mail = EmailMessage()
        mail['To'] = address
        mail['From'] = 'alerts@lendwell.test'
        mail['Subject'] = subject or 'Lendwell sandbox | '+message.split(' · ')[0][:60]
        mail.set_content(message if otp else message+'\n\nSimulation only. No money has moved.')
        with smtplib.SMTP(HOST,self.port,local_hostname='localhost',timeout=2) as conn:
            conn.send_message(mail)
