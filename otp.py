"""Short-lived, purpose-bound email challenges. No OTP in an HTTP response or audit event."""
import base64
import json
import hashlib
import hmac
import re
import secrets
import smtplib
import socket
import ssl
import time
from email.message import EmailMessage
from cryptography.fernet import Fernet,InvalidToken

from ledger import canonical,secret
from service import check,Problem

TTL=300
COOLDOWN=60
ATTEMPTS=5


def mail_settings(env):
    """Relevant private settings only; never return these through an API."""
    return {k:v for k,v in env.items() if k=='OTP_TRANSPORT' or k.startswith(('BREVO_','OTP_TO_','OTP_BIND_'))}


def mailbox(value):
    if not isinstance(value,str) or len(value)>254 or value.count('@')!=1:
        return False
    local,domain=value.rsplit('@',1)
    labels=domain.split('.')
    return (0<len(local)<=64 and not local.startswith('.') and not local.endswith('.') and '..' not in local
            and bool(re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+",local))
            and len(labels)>=2 and all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?',part) for part in labels)
            and bool(re.fullmatch(r'[A-Za-z]{2,63}|xn--[A-Za-z0-9-]{2,59}',labels[-1],re.I)))


class Codes:
    def __init__(self,root,env,local):
        self.key=secret(root/'otp.key')
        self.box=Fernet(base64.urlsafe_b64encode(hmac.digest(self.key,b'pending-fields','sha256')))
        self.env=env
        self.local=local
        self.mode=env.get('OTP_TRANSPORT','local')
        # Accept standard deployment variable names as well as the legacy names.
        self.smtp_host=env.get('BREVO_SMTP_HOST','smtp-relay.brevo.com')
        self.smtp_port=int(env.get('BREVO_SMTP_PORT','587'))
        self.smtp_login=env.get('BREVO_SMTP_LOGIN')
        self.smtp_key=env.get('BREVO_SMTP_KEY') or env.get('BREVO_SMTP_PASSWORD')
        self.sender=env.get('BREVO_SENDER') or env.get('BREVO_SENDER_EMAIL')
        if self.mode not in ('local','brevo'):
            raise ValueError('OTP_TRANSPORT must be local or brevo.')
        if self.mode=='brevo':
            if not (mailbox(self.sender) and self.smtp_login and self.smtp_key
                    ):
                raise ValueError('Set Brevo login, SMTP key and verified sender.')

    def address(self,uid,alias,purpose='login',verified=False):
        if self.mode=='local':
            return alias
        # Only legacy seeded/test accounts may retain an operator's fixture route.
        # New registration and verified email ownership never consult overrides.
        address=alias if purpose=='register' or verified else self.env.get('OTP_TO_'+uid.upper()) or alias
        check(mailbox(address),'No valid email address is associated with this account.',400)
        return address

    def send(self,address,code,purpose,language='en'):
        subject={'register':'registration','activate':'account activation','login':'login'}[purpose]
        title='Lendwell | '+subject+' verification'
        text=(f'Lendwell {subject} verification\n\nYour one-time code is {code}.\n'
              'It expires in 5 minutes. Do not share it. If you did not request this, ignore the message.')
        if language=='te':
            label={'register':'నమోదు','activate':'ఖాతా సక్రియం','login':'లాగిన్'}[purpose]
            # Keep the code and the inbox helper's subject marker compatible in both languages.
            title=f'Lendwell | {label} ధృవీకరణ (verification)'
            text=(f'మీ ఒక్కసారి ఉపయోగించే కోడ్ {code}.\n'
                  'ఈ కోడ్ ఐదు నిమిషాల వరకు చెల్లుతుంది. ఎవరికీ తెలియజేయవద్దు.\n'
                  'మీరు ఈ కోడ్ కోరనట్లయితే, ఈ ఇమెయిల్‌ను విస్మరించండి.')
        try:
            if self.mode=='local':
                return self.local.send(address,text,subject=title,otp=True)
            self.send_email(address,title,text)
        except smtplib.SMTPAuthenticationError:
            raise Problem('Brevo rejected the SMTP login. Run Check-Email.cmd to verify the login and SMTP key.',503) from None
        except smtplib.SMTPRecipientsRefused:
            raise Problem('The email provider rejected the OTP recipient. Check the email address.',503) from None
        except (smtplib.SMTPSenderRefused,smtplib.SMTPDataError):
            raise Problem('The email provider rejected the message. Check sender verification and sending limits.',503) from None
        except (ssl.SSLError,smtplib.SMTPNotSupportedError):
            raise Problem('The mail server could not establish a secure SMTP connection.',503) from None
        except (PermissionError,socket.gaierror,ConnectionError,TimeoutError):
            raise Problem('The app cannot reach the mail server. Check the network and run Check-Email.cmd.',503) from None
        except (OSError,smtplib.SMTPException,ValueError):
            raise Problem('OTP delivery failed. Check the configured SMTP inbox, sender and login.',503) from None

    def send_email(self,address,title,text,message_id=None):
        """Shared configured SMTP relay; only the caller decides the approved payload."""
        check(mailbox(address),'Invalid email address.')
        if self.mode=='local':
            return self.local.send(address,text,subject=title)
        msg=EmailMessage()
        sender_name=self.env.get('BREVO_SENDER_NAME','Lendwell')
        msg['From']=f'{sender_name} <{self.sender}>'
        msg['To']=address
        msg['Subject']=title
        if message_id:
            msg['Message-ID']=message_id
        msg.set_content(text)
        with smtplib.SMTP(self.smtp_host,self.smtp_port,timeout=12) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
            smtp.login(self.smtp_login,self.smtp_key)
            smtp.send_message(msg)

    def mac(self,*fields):
        return hmac.new(self.key,canonical(fields).encode(),hashlib.sha256).hexdigest()

    def issue(self,db,uid,alias,purpose,details,language='en',verified=False,ip=None):
        now=int(time.time())
        address=self.address(uid,alias,purpose,verified)
        db.delete('attempts',lambda item:item['stamp']<now-600)
        db.delete('challenges',lambda ch: ch['expires']<=now)
        current=db.rows('challenges',uid=uid)
        # A changed server-side route invalidates its previous challenge. It
        # must not impose a resend cooldown on the newly assigned inbox.
        if current and (purpose=='register' or current[0]['destination']==self.mac(self.mode,address)):
            check(now-current[0]['issued']>=COOLDOWN,
                  'Please wait 60 seconds before requesting another code.',429)
        buckets=[('otp:'+uid,6),('otp-email:'+self.mac(address.lower()),6)]
        if ip:
            buckets.append(('otp-ip:'+self.mac(ip),90))
        for bucket,limit in buckets:
            recent=db.rows('attempts',bucket=bucket)
            check(sum(r['stamp']>now-600 for r in recent)<limit,'OTP limit reached. Try again in ten minutes.',429)
        if purpose=='register':
            email_bucket='registration-email:'+self.mac(address.lower())
            check(not any(r['stamp']>now-COOLDOWN for r in db.rows('attempts',bucket=email_bucket)),
                  'Please wait 60 seconds before requesting another registration code for this email.',429)
            db.add('attempts',bucket=email_bucket,stamp=now)
        for bucket,_ in buckets:
            db.add('attempts',bucket=bucket,stamp=now)
        code=f'{secrets.randbelow(1000000):06d}'
        token=secrets.token_urlsafe(32)
        key=hashlib.sha256(token.encode()).hexdigest()
        record=dict(uid=uid,purpose=purpose,issued=now,expires=now+TTL,
                    data=self.box.encrypt(canonical(details).encode()).decode(),destination=self.mac(self.mode,address))
        signature=self.mac(key,record,code)
        self.send(address,code,purpose,language)
        db.delete('challenges',lambda ch:ch['uid']==uid)
        db.put('challenges',key,dict(**record,attempts=0,signature=signature))
        return dict(challenge=token,purpose=purpose,expiresIn=TTL,resendIn=COOLDOWN,
                    transport=self.mode,alias=alias if self.mode=='local' else None)

    def lookup(self,db,token):
        check(isinstance(token,str) and 32<=len(token)<=64,'Invalid challenge.')
        key=hashlib.sha256(token.encode()).hexdigest()
        ch=db.get('challenges',key)
        check(ch and ch['expires']>time.time() and ch['attempts']<ATTEMPTS,
              'This code has expired or was used. Start again.',410)
        return key,ch

    def details(self,ch):
        try:
            return json.loads(self.box.decrypt(ch['data'].encode()))
        except (InvalidToken,ValueError,KeyError,AttributeError):
            raise Problem('Invalid challenge. Start again.',410) from None

    def matches(self,key,ch,code,address):
        fields={k:v for k,v in ch.items() if k not in ('attempts','signature')}
        return (isinstance(code,str) and bool(re.fullmatch(r'[0-9]{6}',code))
                and hmac.compare_digest(ch['destination'],self.mac(self.mode,address))
                and hmac.compare_digest(ch['signature'],self.mac(key,fields,code)))
