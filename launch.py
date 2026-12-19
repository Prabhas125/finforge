"""Shared loopback launcher for both app.py and the Windows shortcut."""
import json
import sys
from http.client import HTTPConnection,HTTPException
from threading import Event,Thread
from database import config,Unavailable,Conflict
import webbrowser
from werkzeug.serving import make_server

HOST='127.0.0.1'
DEFAULT_PORT=5051


def configured_port(env):
    value=str(env.get('PORT') or '').strip()
    if not value:
        return DEFAULT_PORT
    if not value.isascii() or not value.isdigit() or not 1<=int(value)<=65535:
        raise ValueError('PORT must be a number from 1 to 65535.')
    return int(value)


def running_instance(port,timeout=3):
    conn=HTTPConnection(HOST,port,timeout=timeout)
    try:
        conn.request('GET','/api/health')
        response=conn.getresponse()
        result=json.loads(response.read(4096))
        if isinstance(result,dict) and result.get('service')=='lendwell':
            # An older server does not report the mail configuration check.
            # Do not silently reuse a process with potentially stale OTP routes.
            return (response.status==200 and result.get('ready') is True
                    and result.get('mailConfigCurrent') is True)
    except (OSError,HTTPException,ValueError):
        pass
    finally:
        conn.close()
    return None


def confirm_ready(server,url,open_browser,failed):
    if running_instance(server.server_port,timeout=15) is not True:
        failed.set()
        # The socket is already bound and the factory verified the database at
        # startup. A temporarily slow or unreachable readiness request must not
        # shut down the listener. API requests still enforce database integrity.
        print(f'Listening at {url}, but readiness could not be confirmed.',flush=True)
        print('Keep this window open. Visit /api/health or run Check-Server.cmd.',flush=True)
        return
    print(f'Ready at {url}  |  Keep this window open. Ctrl+C stops the server.',flush=True)
    if open_browser:
        webbrowser.open(url)


def serve(factory,open_browser=True):
    print('Preparing the local Lendwell sandbox...',flush=True)
    try:
        env=config()
        port=configured_port(env)
        url=f'http://{HOST}:{port}/'
        running=running_instance(port)
        if running is False:
            raise Unavailable('An old or unready Lendwell server is already running. Stop that server (Ctrl+C), then launch again to load the current database and email configuration.')
        if running:
            print('Lendwell is already running at',url,flush=True)
            if open_browser:
                webbrowser.open(url)
            return
        application=factory(settings=env)
    except (Unavailable,Conflict,ValueError) as exc:
        raise SystemExit(str(exc) or 'Database conflict. Reopen Lendwell.') from None
    try:
        server=make_server(HOST,port,application,threaded=True)
    except (OSError,SystemExit):
        raise SystemExit(f'Could not listen on {HOST}:{port}. Close the conflicting server or configure a free PORT.') from None
    print('Database:',application.extensions['store'].backend.label,
          '| OTP transport:',application.extensions['codes'].mode,flush=True)
    print(f'Listening at {url}\nKeep this window open while using Lendwell.',flush=True)
    failed=Event()
    Thread(target=confirm_ready,args=(server,url,open_browser,failed),daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__=='__main__':
    from app import create_app
    # Opening a browser is optional; no desktop apps need to be started by the
    # server itself. Open the printed loopback URL in your existing browser.
    serve(create_app,open_browser='--open-browser' in sys.argv)
