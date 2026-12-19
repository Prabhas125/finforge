"""Interactive local settings. Credentials never belong in source control."""
import getpass
import sys
from check_setup import check_relay
from pathlib import Path
import re
from database import BASE,atomic_file
from dotenv import dotenv_values
from otp import mailbox


def prompt(label):
    return input(label+' > ').strip()


def save(target,values):
    if any("'" in value or '\n' in value or '\r' in value for value in values.values()):
        raise SystemExit('Settings cannot contain single quotes or newlines.')
    target.parent.mkdir(exist_ok=True)
    atomic_file(target,''.join(f"{key}='{value}'\n" for key,value in values.items()).encode())


def setup_email():
    target=BASE/'runtime'/'mail.env'
    if target.exists() and prompt('Replace your current email setup? Type YES')!='YES':
        return
    values={'OTP_TRANSPORT':'brevo','BREVO_SENDER_NAME':'Finforge'}
    values['BREVO_SMTP_LOGIN']=prompt('Brevo SMTP login')
    values['BREVO_SENDER']=prompt('Verified sender email')
    values['BREVO_SMTP_KEY']=getpass.getpass('New Brevo SMTP key (hidden): ').strip()
    if not check_relay(values):
        raise SystemExit('Settings unchanged. Check the SMTP login and key in Brevo.')
    print('New registrations verify their supplied email automatically. Optional legacy routes are only for existing demo logins.')
    for uid in ('admin','user','lender'):
        address=prompt('Legacy test OTP mailbox for '+uid+' (blank to skip)')
        if not address:
            continue
        if not mailbox(address):
            raise SystemExit('Invalid mailbox.')
        values['OTP_TO_'+uid.upper()]=address
    print('Optional: retain a route for an older fixture account. New registered accounts do not require one.')
    while uid:=prompt('Additional user ID or blank to finish'):
        address=prompt('OTP mailbox for '+uid)
        if not re.fullmatch('[a-z][a-z0-9_]{3,23}',uid) or not mailbox(address):
            raise SystemExit('Invalid ID or mailbox.')
        values['OTP_TO_'+uid.upper()]=address

    save(target,values)
    print('Authenticated with Brevo. OTP routing is saved in private runtime/mail.env.')


def rotate_smtp_key():
    """Check a replacement key before changing the existing mail configuration."""
    target=BASE/'runtime'/'mail.env'
    if not target.exists():
        raise SystemExit('Run Configure-Email.cmd to set up this installation first.')
    values=dict(dotenv_values(target,interpolate=False))
    if values.get('OTP_TRANSPORT')!='brevo':
        raise SystemExit('Brevo is not enabled for this installation.')
    if values.get('BREVO_SMTP_HOST','smtp-relay.brevo.com')!='smtp-relay.brevo.com':
        raise SystemExit('Review the saved SMTP host before using the Brevo key updater.')
    key=getpass.getpass('Enter the new Brevo SMTP key (hidden): ').strip()
    if not key or key in (values.get('BREVO_SMTP_KEY'),values.get('BREVO_SMTP_PASSWORD')):
        raise SystemExit('No new key entered. Settings unchanged.')
    values.pop('BREVO_SMTP_PASSWORD',None)
    values['BREVO_SMTP_KEY']=key
    if not check_relay(values):
        raise SystemExit('Authentication did not complete. Settings unchanged.')
    save(target,values)
    print('Replacement key authenticated and saved. Existing routes preserved. Restart Lendwell.')


def authorize_otp_route(uid,address):
    """Add an explicitly authorized demo mailbox without touching SMTP credentials."""
    if not isinstance(uid,str) or not re.fullmatch('[a-z][a-z0-9_]{3,23}',uid) or not mailbox(address):
        raise SystemExit('Enter a valid lowercase user ID and authorized test email address.')
    target=BASE/'runtime'/'mail.env'
    if not target.exists():
        raise SystemExit('Configure Brevo first with Configure-Email.cmd.')
    values=dict(dotenv_values(target,interpolate=False))
    if values.get('OTP_TRANSPORT')!='brevo':
        raise SystemExit('Brevo is not enabled for this installation.')
    key='OTP_TO_'+uid.upper()
    if values.get(key):
        if values[key].lower()==address.lower():
            return False
        raise SystemExit('This ID already has an OTP route. Existing routes cannot be replaced with this command.')
    values[key]=address.lower()
    save(target,values)
    return True


def setup_otp_route():
    print('Add a mailbox for a demo account. Use only an inbox you have permission to use.')
    uid=prompt('New user ID')
    address=prompt('Authorized email address')
    if prompt('Authorize this test inbox? Type YES')!='YES':
        return
    added=authorize_otp_route(uid,address)
    print('OTP route saved.' if added else 'That OTP route is already configured.')
    print('Restart Lendwell and register using that exact user ID and email.')


def setup():
    target=BASE/'runtime'/'settings.env'
    previous=dotenv_values(target,interpolate=False) if target.exists() else {}
    if target.exists() and prompt('Replace the current local settings? Type YES')!='YES':
        return
    print('1. MySQL    2. Firebase Realtime Database    3. Offline rehearsal')
    choice=prompt('Select 1, 2 or 3')
    if choice not in ('1','2','3'):
        raise SystemExit('Select a valid mode.')
    values={'DATABASE_MODE':'mysql' if choice=='1' else 'offline' if choice=='3' else 'firebase'}
    if choice=='1':
        values['MYSQL_HOST']=prompt('MySQL host [127.0.0.1]') or '127.0.0.1'
        values['MYSQL_PORT']=prompt('MySQL port [3306]') or '3306'
        values['MYSQL_DATABASE']=prompt('MySQL database [finforge]') or 'finforge'
        values['MYSQL_USER']=prompt('MySQL user [root]') or 'root'
        values['MYSQL_PASSWORD']=getpass.getpass('MySQL password (hidden): ').strip()
        # Preserve Firebase source credentials until the one-time migration is complete.
        for key in ('FIREBASE_DATABASE_URL','GOOGLE_APPLICATION_CREDENTIALS'):
            if previous.get(key):
                values[key]=previous[key]
    elif choice=='2':
        values['FIREBASE_DATABASE_URL']=prompt('Your Firebase Realtime Database HTTPS URL')
        if not re.fullmatch(r'https://[a-z0-9-]+(?:\.[a-z0-9-]+)?\.(?:firebaseio\.com|firebasedatabase\.app)/?',values['FIREBASE_DATABASE_URL']):
            raise SystemExit('Enter your own Firebase Realtime Database root URL.')
        values['GOOGLE_APPLICATION_CREDENTIALS']=prompt('Absolute path to private service account JSON').strip('"')
        if not Path(values['GOOGLE_APPLICATION_CREDENTIALS']).is_file():
            raise SystemExit('The service-account file was not found. Check the absolute path.')
    save(target,values)
    print('Saved the storage settings in runtime/settings.env.')
    if (target.parent/'mail.env').exists():
        print('Keeping your existing OTP setup.')
    elif choice!='3' and prompt('Use Brevo for email OTP? Type YES, otherwise use the local inbox')=='YES':
        setup_email()


if __name__=='__main__':
    if '--gemini' in sys.argv:
        key=getpass.getpass('Gemini API key (hidden): ').strip()
        if not key:
            raise SystemExit('No key entered.')
        save(BASE/'runtime'/'chat.env',{'GEMINI_API_KEY':key})
        print('Saved Gemini configuration in the private runtime directory.')
    elif '--rotate-smtp' in sys.argv:
        rotate_smtp_key()
    elif '--authorize-otp' in sys.argv:
        setup_otp_route()
    elif '--email' in sys.argv:
        setup_email()
    else:
        setup()
