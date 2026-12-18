"""Desktop launcher. Bind loopback before opening the system browser."""
import os
import webbrowser
from werkzeug.serving import make_server
from app import create_app

if __name__=='__main__':
    print('Preparing the local Lendwell sandbox...',flush=True)
    server=make_server('127.0.0.1',int(os.getenv('PORT','5050')),create_app(),threaded=True)
    url=f'http://127.0.0.1:{server.server_port}/'
    print(f'Open {url}  |  Admin sign-in in runtime/admin.txt  |  Ctrl+C to stop',flush=True)
    webbrowser.open(url)
    server.serve_forever()
