"""Read-only connectivity checks. Does not send any messages or initialize accounts."""
import smtplib
import ssl
import socket
import sys
from database import config,location,Store,Unavailable
from otp import mailbox


def check_services():
    env=config()
    root=location(env)
    print('Storage mode',root.name)
    try:
        store=Store(root,env)
        state=store.begin()
        if state.empty:
            print('Target is empty. Starting the app will initialize the three demo accounts.')
        else:
            print('Existing installation, account count',len(state.rows('users')))
    except (Unavailable,OSError,ValueError) as error:
        print('Database check failed.',str(error))
        return False
    return check_relay(env)


def check_relay(env):
    if env.get('OTP_TRANSPORT','local')=='local':
        print('Local test inbox selected. No external messages will be sent.')
        return True
    if not (env.get('BREVO_SMTP_LOGIN') and (env.get('BREVO_SMTP_KEY') or env.get('BREVO_SMTP_PASSWORD'))
            and mailbox(env.get('BREVO_SENDER') or env.get('BREVO_SENDER_EMAIL'))):
        print('Complete the private Brevo settings.')
        return False
    try:
        with smtplib.SMTP(env.get('BREVO_SMTP_HOST','smtp-relay.brevo.com'),
                          int(env.get('BREVO_SMTP_PORT','587')),timeout=12) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
            smtp.login(env['BREVO_SMTP_LOGIN'],env.get('BREVO_SMTP_KEY') or env['BREVO_SMTP_PASSWORD'])
    except smtplib.SMTPAuthenticationError as exc:
        print(f'Brevo rejected SMTP authentication (code {exc.smtp_code}).')
        return False
    except PermissionError:
        print('Network access to SMTP was denied. Authentication could not be verified.')
        return False
    except socket.gaierror:
        print('SMTP host lookup failed. Check the hostname and DNS.')
        return False
    except ssl.SSLError:
        print('Could not establish trusted TLS. Check the server and certificate.')
        return False
    except OSError:
        print('Could not complete the connection to the Brevo SMTP relay.')
        return False
    except ValueError:
        print('Check the configured Brevo SMTP host and port.')
        return False
    print('SMTP authentication succeeded. Sender verification and delivery require a real OTP request.')
    return True


def check_email_only():
    """Test saved routes and SMTP without opening a database or sending a message."""
    env=config()
    if env.get('OTP_TRANSPORT')!='brevo':
        print('Brevo is disabled. Run Configure-Email.cmd to enable email verification.')
        return False
    routes={}
    for uid in ('admin','user','lender'):
        address=env.get('OTP_TO_'+uid.upper())
        if mailbox(address):
            routes[uid]=address.lower()
            print(uid,'has an OTP route.')
        else:
            print(uid,'has no optional legacy OTP route.')
    if len(set(routes.values()))<len(routes):
        print('Some roles share an inbox. Use separate inboxes for independent access.')
    from launch import running_instance,configured_port
    live=running_instance(configured_port(env),timeout=5)
    if live is False:
        print('WARNING: The running server is old or its email configuration is stale. Stop the existing server, then run Start-Lendwell.cmd.')
    elif live is True:
        print('Running server confirmed: current email configuration loaded.')
    print('Checking SMTP authentication only. No mail will be sent.')
    return check_relay(env) and live is not False


def check_server_only():
    """Inspect the configured database and HTTP listener without sending mail."""
    from ledger import Chain
    from launch import configured_port, running_instance
    env=config()
    try:
        port=configured_port(env)
        root=location(env)
        state=Store(root,env).begin()
        if state.empty:
            print('Database is empty. Start Lendwell to provision a new demo.')
            database_ok=False
        elif not all((root/name).is_file() for name in ('issuer.key','vault.key','head.json','otp.key')):
            print('Database found, but its original runtime files are missing.')
            database_ok=False
        else:
            database_ok=Chain(root).verify(state)['ok']
            print('Database reachable. Account count:',len(state.rows('users')))
            print('Ledger integrity:', 'PASS' if database_ok else 'FAIL')
    except (Unavailable,ValueError,OSError) as exc:
        print('Database or port configuration check failed:',str(exc))
        return False
    print('OTP transport:',env.get('OTP_TRANSPORT','local'))
    url=f'http://127.0.0.1:{port}/'
    result=running_instance(port,timeout=5)
    if result is True:
        print('Lendwell is running and ready:',url)
    elif result is False:
        print('Lendwell is listening, but the database or email configuration readiness check failed:',url)
        print('Stop the existing server and run Start-Lendwell.cmd again.')
    else:
        print('Lendwell cannot be reached at',url)
        print('Run Start-Lendwell.cmd and leave its window open.')
    return database_ok and result is True


if __name__=='__main__':
    check=(check_email_only if '--email-only' in sys.argv else
           check_server_only if '--server-only' in sys.argv else check_services)
    raise SystemExit(0 if check() else 1)
