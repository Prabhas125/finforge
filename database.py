"""Server-only Firebase Realtime Database access and snapshot transactions."""
import copy
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from threading import RLock

import requests
from dotenv import dotenv_values

BASE = Path(__file__).resolve().parent
SCOPES = ['https://www.googleapis.com/auth/userinfo.email',
          'https://www.googleapis.com/auth/firebase.database']
TABLES = ('users','products','loans','offers','routes','transfers','documents',
          'blocks','sessions','attempts','challenges','notices','bank_accounts','lender_profiles','assessments',
          'conversations','messages','chat_notifications','chat_audit')
OPTIONAL = {'users':['category'],'offers':['rate'],'loans':['chosen','funded'],
            'documents':['loan','lender'],'blocks':['loan']}


class Conflict(Exception):
    pass


class Unavailable(Exception):
    pass


def config():
    return {**dotenv_values(BASE/'.env',interpolate=False),
            **dotenv_values(BASE/'runtime'/'chat.env',interpolate=False),
            **dotenv_values(BASE/'runtime'/'settings.env',interpolate=False),
            **dotenv_values(BASE/'runtime'/'mail.env',interpolate=False),**os.environ}


def clean(value):
    """RTDB omits nulls and empty maps. Keep signed representations stable."""
    if isinstance(value,dict):
        return {k:clean(v) for k,v in value.items() if v is not None and v!={}}
    return value


def atomic_file(path,content):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(content)
    os.replace(f.name,path)


class Offline:
    """Explicit single-process rehearsal mode, never a cloud failover."""
    label='Offline rehearsal'
    def __init__(self,root):
        self.path=root/'rehearsal.json'

    def read(self):
        if not self.path.exists():
            return None,None
        raw=self.path.read_bytes()
        return json.loads(raw),hashlib.sha256(raw).hexdigest()

    def write(self,data,tag):
        if self.read()[1]!=tag:
            raise Conflict()
        atomic_file(self.path,json.dumps(data,sort_keys=True).encode())


class Firebase:
    def __init__(self,env):
        self.http=requests.Session()
        self.http.trust_env=False
        self.params={}
        self.credentials=None
        if env.get('FIREBASE_DATABASE_EMULATOR_HOST'):
            host=env['FIREBASE_DATABASE_EMULATOR_HOST']
            if not re.fullmatch(r'127\.0\.0\.1:\d{1,5}',host):
                raise ValueError('Use a loopback Firebase emulator host.')
            self.label='Firebase emulator'
            base='http://'+host
            self.params={'ns':'demo-lendwell-default-rtdb'}
            self.http.headers['Authorization']='Bearer owner'
        else:
            base=(env.get('FIREBASE_DATABASE_URL') or '').rstrip('/')
            if not base:
                raise Unavailable('Set FIREBASE_DATABASE_URL in your private configuration.')
            if not re.fullmatch(r'https://[a-z0-9-]+(?:\.[a-z0-9-]+)?\.(?:firebaseio\.com|firebasedatabase\.app)',base):
                raise ValueError('Set the HTTPS root URL of your Firebase Realtime Database.')
            from google.oauth2 import service_account
            path=env.get('GOOGLE_APPLICATION_CREDENTIALS')
            from google.auth.exceptions import GoogleAuthError
            if not path:
                raise Unavailable('Provide the Firebase service-account file path in the private setup.')
            try:
                self.credentials=service_account.Credentials.from_service_account_file(path,scopes=SCOPES)
            except (OSError,ValueError,GoogleAuthError):
                raise Unavailable('Configure the Firebase service-account file with python configure.py.') from None
            self.label='Firebase Realtime Database'
        self.url=base+'/lendwell/v2.json'

    def check_privacy(self):
        if self.credentials is None:
            return
        try:
            with self.http.get(self.url,params={'shallow':'true'},stream=True,
                               timeout=(5,12),allow_redirects=False) as response:
                if response.status_code not in (401,403):
                    raise Unavailable('Expected anonymous access to be denied. Check Firebase rules before startup.')
        except requests.RequestException:
            raise Unavailable('Could not verify Firebase access rules.') from None

    def request(self,method,**kwargs):
        headers=kwargs.pop('headers',{})
        if self.credentials:
            from google.auth.transport.requests import Request
            from google.auth.exceptions import GoogleAuthError
            try:
                self.credentials.before_request(Request(),method,self.url,headers)
            except GoogleAuthError:
                raise Unavailable('Firebase authentication failed.') from None
        try:
            response=self.http.request(method,self.url,params=self.params,headers=headers,
                                       timeout=(5,18),allow_redirects=False,**kwargs)
        except requests.RequestException:
            raise Unavailable('Firebase connection failed. Check network access.') from None
        if response.status_code==412:
            raise Conflict()
        if response.status_code!=200:
            raise Unavailable(f'Firebase returned HTTP {response.status_code}. Check database URL and access.')
        return response

    def read(self):
        res=self.request('GET',headers={'X-Firebase-ETag':'true'})
        tag=res.headers.get('ETag')
        if not tag:
            raise Unavailable('Missing Firebase ETag.')
        return res.json(),tag

    def write(self,data,tag):
        self.request('PUT',headers={'If-Match':tag},json=data)


class MySQL:
    """SQL-backed compare-and-swap store for the application's JSON snapshot."""
    label='MySQL'

    def __init__(self,env):
        try:
            import mysql.connector
            self.connector=mysql.connector
        except ImportError:
            raise Unavailable('Install the MySQL driver from requirements.txt.') from None
        self.host=env.get('MYSQL_HOST','127.0.0.1')
        self.port=int(env.get('MYSQL_PORT','3306'))
        self.user=env.get('MYSQL_USER','root')
        self.password=env.get('MYSQL_PASSWORD','')
        self.database=env.get('MYSQL_DATABASE','finforge')
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}',self.database):
            raise ValueError('MYSQL_DATABASE must be a simple database name.')
        try:
            server=self.connector.connect(host=self.host,port=self.port,user=self.user,
                password=self.password,connection_timeout=5,charset='utf8mb4')
            cur=server.cursor()
            cur.execute(f'CREATE DATABASE IF NOT EXISTS `{self.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
            server.commit()
            cur.close();server.close()
            with self._connect() as conn:
                cur=conn.cursor()
                cur.execute('''CREATE TABLE IF NOT EXISTS application_state (
                    id TINYINT UNSIGNED NOT NULL PRIMARY KEY,
                    revision BIGINT UNSIGNED NOT NULL,
                    state JSON NOT NULL,
                    CONSTRAINT one_application_state CHECK (id=1)
                ) ENGINE=InnoDB''')
                conn.commit();cur.close()
        except self.connector.Error:
            raise Unavailable('Could not connect to MySQL or initialize the finforge database.') from None

    def _connect(self):
        return self.connector.connect(host=self.host,port=self.port,user=self.user,
            password=self.password,database=self.database,connection_timeout=5,
            charset='utf8mb4',autocommit=False)

    def read(self):
        try:
            with self._connect() as conn:
                cur=conn.cursor()
                cur.execute('SELECT revision,state FROM application_state WHERE id=1')
                row=cur.fetchone();cur.close()
                if row is None:
                    return None,None
                state=row[1]
                if isinstance(state,(bytes,bytearray)):
                    state=state.decode()
                if isinstance(state,str):
                    state=json.loads(state)
                return state,int(row[0])
        except (self.connector.Error,ValueError,TypeError):
            raise Unavailable('Could not read the MySQL application data.') from None

    def write(self,data,tag):
        payload=json.dumps(data,separators=(',',':'),ensure_ascii=False)
        try:
            with self._connect() as conn:
                cur=conn.cursor()
                if tag is None:
                    cur.execute('INSERT INTO application_state (id,revision,state) VALUES (1,1,%s)',(payload,))
                else:
                    cur.execute('UPDATE application_state SET revision=revision+1,state=%s WHERE id=1 AND revision=%s',(payload,tag))
                    if cur.rowcount!=1:
                        conn.rollback();raise Conflict()
                conn.commit();cur.close()
        except self.connector.IntegrityError:
            raise Conflict() from None
        except self.connector.Error:
            raise Unavailable('Could not save the MySQL application data.') from None


class Store:
    def __init__(self,root,env):
        self.lock=RLock()
        mode=env.get('DATABASE_MODE','firebase')
        if mode=='offline':
            self.backend=Offline(root)
        elif mode=='mysql':
            from mysql_store import MySQL as RelationalMySQL
            self.backend=RelationalMySQL(env)
        else:
            self.backend=Firebase(env)
        if isinstance(self.backend,Firebase):
            self.backend.check_privacy()

    def begin(self):
        data,tag=self.backend.read()
        if data is not None and (not isinstance(data,dict) or data.get('schema')!=2):
            raise Unavailable('Unrecognized data under lendwell/v2. Initialization refused.')
        return Snapshot(self.backend,data,tag)


class Snapshot:
    def __init__(self,backend,data,tag):
        self.backend,self.tag=backend,tag
        self.empty=data is None
        self.data=data if data is not None else {'schema':2}
        for table in TABLES:
            self.data.setdefault(table,{})
        for table,fields in OPTIONAL.items():
            for row in self.data[table].values():
                for field in fields:
                    row.setdefault(field,None)
        self.original=copy.deepcopy(self.data)

    def rows(self,table,**where):
        rows=[r for r in self.data[table].values() if all(r.get(k)==v for k,v in where.items())]
        return sorted(rows,key=lambda r:r.get('height',r.get('id',0)))

    def get(self,table,key):
        return self.data[table].get('k'+str(key))

    def put(self,table,key,row):
        if self.get(table,key) is not None:
            raise Conflict()
        self.data[table]['k'+str(key)]=row

    def add(self,table,**fields):
        i=max((row['id'] for row in self.data[table].values()),default=0)+1
        self.put(table,i,dict(id=i,**fields))
        return i

    def delete(self,table,predicate):
        if table=='blocks':
            raise Conflict()
        for k,v in list(self.data[table].items()):
            if predicate(v):
                del self.data[table][k]

    def rollback(self):
        self.data=copy.deepcopy(self.original)

    def commit(self):
        if self.data==self.original and not self.empty:
            return
        if any(self.data['blocks'].get(k)!=v for k,v in self.original['blocks'].items()):
            raise Conflict()
        for table in ('chat_audit','messages','conversations','chat_notifications'):
            for key,old in self.original[table].items():
                row=self.data[table].get(key)
                if not row:
                    raise Conflict()
                mutable={'chat_audit':set(), 'messages':{'delivered_at','read_at','status'},
                         'conversations':{'updated','status'},'chat_notifications':{'status','updated','error'}}[table]
                if {k:v for k,v in row.items() if k not in mutable}!={k:v for k,v in old.items() if k not in mutable}:
                    raise Conflict()
        self.backend.write(clean(self.data),self.tag)


def location(env):
    mode=env.get('DATABASE_MODE','firebase')
    if mode not in ('firebase','offline','mysql'):
        raise ValueError('DATABASE_MODE must be firebase, mysql or offline.')
    if mode=='offline' and (env.get('FIREBASE_DATABASE_URL') or env.get('FIREBASE_DATABASE_EMULATOR_HOST')):
        raise ValueError('Choose either offline rehearsal or Firebase.')
    if env.get('FIREBASE_DATABASE_URL') and env.get('FIREBASE_DATABASE_EMULATOR_HOST'):
        raise ValueError('Choose a single Firebase target.')
    target='offline' if mode=='offline' else 'mysql' if mode=='mysql' else ('emulator' if env.get('FIREBASE_DATABASE_EMULATOR_HOST') else 'firebase')
    return BASE/'runtime'/target
