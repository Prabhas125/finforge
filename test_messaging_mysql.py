"""Opt-in, disposable MySQL integration test; no real messages or SMTP."""
import secrets
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from database import config
from mysql_store import MySQL,PRIMARY_KEYS,FINANCE_TABLES
from app import create_app
from test_workflow import Client
from test_messaging import Messaging
from test_messaging_inprocess import MemoryVault,FileMail


def run():
    env=config()
    if env.get('DATABASE_MODE')!='mysql' or env.get('MYSQL_HOST','127.0.0.1') not in ('127.0.0.1','localhost','::1'):
        raise SystemExit('Use an explicitly configured local MySQL instance.')
    source=MySQL(env)
    name='finforge_chat_test_'+secrets.token_hex(8)
    with source._connect() as conn,conn.cursor() as cur:
        definitions=[]
        for table in ('bank_accounts',*PRIMARY_KEYS,'application_state',*FINANCE_TABLES[1:]):
            cur.execute(f'SHOW CREATE TABLE `{table}`');definitions.append(cur.fetchone()[1])
        cur.execute(f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
    try:
        with source.connector.connect(host=source.host,port=source.port,user=source.user,password=source.password,database=name) as conn,conn.cursor() as cur:
            for definition in definitions:cur.execute(definition)
        with tempfile.TemporaryDirectory() as folder,patch('app.Vault',MemoryVault),patch('app.Mail',FileMail):
            settings=dict(env,MYSQL_DATABASE=name,OTP_TRANSPORT='local',CHAT_ADMIN_TRANSCRIPTS='0',GEMINI_API_KEY='')
            app=create_app(Path(folder),settings)
            ext=app.extensions
            try:
                admin=Client(app).login('admin');clients=[]
                for uid,kind,typ,role in [('scratchone','Individual','Individual','borrower'),('scratchtwo','Business','Business','both')]:
                    user=Client(app);challenge=user.post('register',202,**Messaging.fields(uid,kind,typ,role));user.complete(challenge,201)
                    if role=='both':admin.post('admin',id=uid,status='Approved')
                    clients.append(user.login(uid,'Demonstration!123'))
                a,b=clients;cid=a.post('messages/conversations',201,user_id='scratchtwo')['id']
                assert b.post('messages/conversations',user_id='scratchone')['id']==cid
                nonce=secrets.token_urlsafe(18);message=a.post(f'messages/conversations/{cid}/send',201,content='Synthetic SQL communication test',nonce=nonce)['message']
                assert a.post(f'messages/conversations/{cid}/send',content=message['content'],nonce=nonce)['message']['id']==message['id']
                b.post(f'messages/conversations/{cid}/receipt',ids=[message['id']],read=True)
                b.post('logout');b.login('scratchtwo','Demonstration!123')
                result=b.c.get(f'/api/messages/conversations/{cid}').json
                assert result['messages'][0]['status']=='read'
                deadline=time.monotonic()+20
                while time.monotonic()<deadline:
                    rows=ext['store'].begin().rows('chat_notifications',message=message['id'])
                    if rows and rows[0]['status']=='delivered':break
                    time.sleep(.15)
                else:raise AssertionError('Outbox did not deliver to local test double')
                with ext['store'].backend._connect() as sql,sql.cursor() as cur:
                    cur.execute('SELECT sender_user_id,receiver_user_id,message_content,message_status FROM messages WHERE message_id=%s',(message['id'],))
                    assert cur.fetchone()==('scratchone','scratchtwo','Synthetic SQL communication test','read')
                    cur.execute('SELECT COUNT(*) FROM conversations');assert cur.fetchone()[0]==1
                    cur.execute('SELECT COUNT(*) FROM chat_notifications');assert cur.fetchone()[0]==1
                    cur.execute('SELECT COUNT(*) FROM chat_audit');assert cur.fetchone()[0]>=4
                assert ext['chain'].verify(ext['store'].begin())['ok']
                print('PASS: MySQL migration, universal enrollment, canonical conversation, message/receipt persistence, outbox and audit.')
            finally:
                ext['stop'].set();ext['wake'].set();ext['worker'].join(10)
    finally:
        # Remove only the explicitly generated and validated empty-test schema.
        assert name.startswith('finforge_chat_test_') and len(name)==35
        with source._connect() as conn,conn.cursor() as cur:
            cur.execute(f'DROP DATABASE `{name}`')


if __name__=='__main__':
    from run_safe_tests import loopback_only
    sys.addaudithook(loopback_only)
    run()
