"""Relational MySQL adapter for the existing lending_platform tables."""
import json
import re
from datetime import datetime, timezone
from decimal import Decimal

from database import Conflict, TABLES, Unavailable, clean
from finance import BANK_FIELDS, LENDING_FINANCIALS


PRIMARY_KEYS={
    'users':'user_key','blocks':'block_key','documents':'document_key','notices':'notice_key',
    'products':'product_key','loans':'loan_id','offers':'offer_id','routes':'route_id',
    'attempts':'attempt_id','sessions':'session_id','transfers':'transfer_id','challenges':'challenge_id'
}
EPHEMERAL={'attempts','sessions','challenges'}
FINANCE_TABLES=('bank_accounts','lender_profiles','assessments')
CHAT_KEYS={'conversations':'conversation_id','messages':'message_id',
           'chat_notifications':'notification_id','chat_audit':'audit_id'}
BANK_DATA_COLUMNS=('account_number','bank_id','kind','summary',*BANK_FIELDS,*LENDING_FINANCIALS)


def columns_sql(columns):
    return ','.join(f'`{column}`' for column in columns)


def _json(value):
    return json.dumps(value,separators=(',',':'),ensure_ascii=False)


def _unjson(value):
    if isinstance(value,(dict,list)):
        return value
    if isinstance(value,(bytes,bytearray)):
        value=value.decode()
    return json.loads(value) if isinstance(value,str) else value


def _dt(value):
    if value is None:
        return None
    if isinstance(value,datetime):
        return value.replace(tzinfo=None)
    if isinstance(value,(int,float)):
        return datetime.fromtimestamp(value,timezone.utc).replace(tzinfo=None)
    try:
        return datetime.fromisoformat(str(value).replace('Z','+00:00')).replace(tzinfo=None)
    except ValueError:
        return None


def _extra(table,row):
    """Project the app record onto the existing SQL columns; app_data retains full fidelity."""
    key_id=lambda field: None if row.get(field) is None else 'k'+str(row[field])
    created=_dt(row.get('created'))
    if table=='users':
        return dict(user_key='k'+row['id'],id=row['id'],name=row['name'],role=row['role'],email=row['email'],
                    proof=_json(_unjson(row['proof'])),status=row['status'],profile=_json(_unjson(row['profile'])),
                    category=row.get('category'),password=row['password'],activated=int(row['activated']),
                    account_number=row.get('account_number'),bank_id=row.get('bank_id'))
    if table=='blocks':
        return dict(block_key='k'+str(row['height']),hash=row['hash'],loan=key_id('loan'),actor=row['actor'],
                    event=row['event'],height=row['height'],created=created,payload=_json(_unjson(row['payload'])),
                    previous=row['previous'],signature=row['signature'])
    if table=='documents':
        return dict(document_key=key_id('id'),id=row['id'],cid=row['cid'],loan=key_id('loan'),name=row['name'],
                    owner=row['owner'],lender=row.get('lender'),created=created)
    if table=='notices':
        return dict(notice_key=key_id('id'),id=row['id'],uid=row['uid'],mail=row.get('mail','queued'),
                    seen=int(row.get('seen',0)),created=created,message=row['message'])
    if table=='products':
        return dict(product_key='k'+row['category'],category=row['category'],enabled=int(row['enabled']))
    if table=='loans':
        return dict(loan_id=key_id('id'),borrower_id=row['owner'],lender_id=None,amount=row['amount'],
                    interest_rate=None,duration=row['months'],category=row['category'],status=row['state'],created=created,
                    income=row['income'],employment=row['employment'],ifsc=row['ifsc'],risk=_json(_unjson(row['risk'])),
                    chosen=row.get('chosen'),paid=row.get('paid',0),total=row.get('total',0),funded=_dt(row.get('funded')))
    if table=='offers':
        return dict(offer_id=key_id('id'),loan_id=key_id('loan'),lender_id=row['lender'],amount=None,
                    interest_rate=None if row.get('rate') is None else Decimal(row['rate'])/100,
                    status=row['state'],created=created,reason=row.get('reason'),terms=row.get('terms'))
    if table=='routes':
        return dict(route_id=key_id('id'),loan_id=key_id('loan'),lender_id=row['lender'],status='routed',
                    details=_json({'lender':row['lender']}))
    if table=='attempts':
        return dict(attempt_id=key_id('id'),user_id=None,attempts_count=0,created=created,
                    bucket=row['bucket'],stamp=row['stamp'])
    if table=='sessions':
        return dict(session_id='k'+row['key'],user_id=row['uid'],token=row['key'],created=None,
                    expires=_dt(row['expires']),csrf=row['csrf'])
    if table=='transfers':
        return dict(transfer_id=key_id('id'),loan_id=key_id('loan'),sender_id=row.get('actor'),receiver_id=None,
                    amount=row['amount'],status=row['kind'],created=created,kind=row['kind'],reference=row['reference'])
    if table=='challenges':
        return dict(challenge_id=row.get('_key'),user_id=row['uid'],challenge_data=_json(row),status=row['purpose'],
                    created=_dt(row.get('issued')),purpose=row['purpose'],issued=row['issued'],expires=row['expires'],
                    attempts=row.get('attempts',0),data=row['data'],destination=row['destination'],signature=row['signature'])
    raise ValueError('Unsupported table.')


def _chat_columns(table,row):
    if table=='conversations':
        return dict(conversation_id=row['id'],participant_one_id=row['one'],participant_two_id=row['two'],
                    created_at=_dt(row['created']),updated_at=_dt(row['updated']),conversation_status=row['status'])
    if table=='messages':
        return dict(message_id=row['id'],conversation_id=row['conversation'],sender_user_id=row['sender'],
                    receiver_user_id=row['receiver'],client_nonce=row['nonce'],message_content=row['content'],
                    sent_at=_dt(row['sent']),delivered_at=_dt(row.get('delivered_at')),read_at=_dt(row.get('read_at')),
                    message_status=row['status'])
    if table=='chat_notifications':
        return dict(notification_id=row['id'],message_id=row['message'],receiver_user_id=row['receiver'],
                    delivery_status=row['status'],created_at=_dt(row['created']),updated_at=_dt(row['updated']))
    return dict(audit_id=row['id'],conversation_id=row['conversation'],actor_id=row['actor'],
                event_type=row['event'],created_at=_dt(row['created']))


class MySQL:
    label='MySQL'

    def __init__(self,env,require_app_data=True):
        try:
            import mysql.connector
            self.connector=mysql.connector
        except ImportError:
            raise Unavailable('Install the MySQL driver from requirements.txt.') from None
        self.host=env.get('MYSQL_HOST','localhost')
        self.port=int(env.get('MYSQL_PORT','3306'))
        self.user=env.get('MYSQL_USER','root')
        self.password=env.get('MYSQL_PASSWORD','')
        self.database=env.get('MYSQL_DATABASE','finforge')
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}',self.database):
            raise ValueError('MYSQL_DATABASE must be a simple database name.')
        try:
            with self._connect() as conn:
                cur=conn.cursor()
                cur.execute('SHOW TABLES')
                found={row[0] for row in cur.fetchall()}
                required=set(PRIMARY_KEYS)|{'application_state'}
                missing=required-found
                if missing:
                    raise Unavailable('Missing required existing MySQL tables: '+', '.join(sorted(missing)))
                if require_app_data and set(FINANCE_TABLES)-found:
                    raise Unavailable('Run python migrate_lending_ai.py before starting MySQL mode.')
                if require_app_data:
                    cur.execute("SHOW COLUMNS FROM bank_accounts LIKE 'account_number'")
                    bank_pk=cur.fetchone()
                    if not bank_pk or bank_pk[3]!='PRI':
                        raise Unavailable('Run python migrate_bank_accounts.py before starting MySQL mode.')
                    for table in PRIMARY_KEYS:
                        cur.execute(f'SHOW COLUMNS FROM `{table}` LIKE %s',('app_data',))
                        if not cur.fetchone():
                            raise Unavailable('Apply the additive app_data migration before starting the app.')
                    if not set(CHAT_KEYS)<=found:
                        from migrate_messaging import migrate
                        migrate(cur)
                    else:
                        cur.execute("SHOW COLUMNS FROM users LIKE 'email'")
                        column=cur.fetchone()
                        cur.execute("SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='conversations' AND CONSTRAINT_NAME='ck_conversation_order_bytes'")
                        has_order=cur.fetchone()[0]
                        if not has_order or (column and column[1].lower()=='varchar(150)'):
                            from migrate_messaging import migrate
                            migrate(cur)
                conn.commit();cur.close()
        except self.connector.Error:
            raise Unavailable('Could not connect to the configured existing MySQL database.') from None

    def _connect(self):
        return self.connector.connect(host=self.host,port=self.port,user=self.user,
            password=self.password,database=self.database,connection_timeout=6,
            charset='utf8mb4',autocommit=False)

    def read(self):
        try:
            with self._connect() as conn:
                conn.start_transaction(isolation_level='REPEATABLE READ',consistent_snapshot=True)
                cur=conn.cursor()
                cur.execute('SELECT revision FROM application_state WHERE id=1')
                meta=cur.fetchone()
                data={'schema':2,**{table:{} for table in TABLES}};total=0
                cur.execute(f'SELECT {columns_sql(BANK_DATA_COLUMNS)} FROM bank_accounts')
                for values in cur.fetchall():
                    row=dict(zip(BANK_DATA_COLUMNS,values))
                    data['bank_accounts']['k'+row['account_number']]=row
                for table,primary in {**PRIMARY_KEYS, **dict.fromkeys(FINANCE_TABLES[1:],'row_key')}.items():
                    extra=',account_number,bank_id' if table=='users' else ''
                    cur.execute(f'SELECT `{primary}`,app_data{extra} FROM `{table}`')
                    rows=cur.fetchall();total+=len(rows)
                    for sql_key,payload,*account_link in rows:
                        if payload is None:
                            raise Unavailable('The additive MySQL data migration is incomplete.')
                        storage_key=str(sql_key)
                        if table in ('sessions','challenges') and not storage_key.startswith('k'):
                            storage_key='k'+storage_key
                        record=_unjson(payload)
                        if account_link:
                            record.update(account_number=account_link[0],bank_id=account_link[1])
                        data[table][storage_key]=record
                for table,primary in CHAT_KEYS.items():
                    cur.execute(f'SELECT `{primary}`,app_data FROM `{table}`')
                    for key,payload in cur.fetchall():
                        data[table]['k'+str(key)]=_unjson(payload)
                cur.close();conn.rollback()
                if not meta and not total:
                    return None,None
                return data,int(meta[0]) if meta else None
        except (self.connector.Error,ValueError,TypeError):
            raise Unavailable('Could not read the existing MySQL tables.') from None

    def write(self,data,tag):
        data={'schema':2,**{table:data.get(table,{}) for table in TABLES}}
        mirror_rows={key:value for key,value in data.items() if key not in FINANCE_TABLES and key not in CHAT_KEYS}
        mirror_rows['users']={key:{k:v for k,v in row.items() if k not in ('account_number','bank_id')}
                              for key,row in data['users'].items()}
        mirror=_json(mirror_rows)
        try:
            with self._connect() as conn:
                cur=conn.cursor()
                cur.execute('SELECT revision FROM application_state WHERE id=1 FOR UPDATE')
                meta=cur.fetchone()
                if tag is None:
                    if meta:
                        raise Conflict()
                    cur.execute('INSERT INTO application_state (id,revision,state) VALUES (1,1,%s)',(mirror,))
                    new_revision=1
                else:
                    if not meta or int(meta[0])!=int(tag):
                        raise Conflict()
                    new_revision=int(tag)+1

                live_keys={table:set(data[table]) for table in TABLES}
                bank_fields=columns_sql(BANK_DATA_COLUMNS)
                bank_params=','.join(['%s']*len(BANK_DATA_COLUMNS))
                cur.execute('SELECT account_number FROM bank_accounts')
                existing_accounts={item[0] for item in cur.fetchall()}
                for row in data['bank_accounts'].values():
                    if row['account_number'] not in existing_accounts:
                        cur.execute(f'INSERT INTO bank_accounts ({bank_fields}) VALUES ({bank_params})',
                                    tuple(row[col] for col in BANK_DATA_COLUMNS))
                for table,primary in PRIMARY_KEYS.items():
                    if table in EPHEMERAL:
                        cur.execute(f'SELECT `{primary}` FROM `{table}`')
                        old={str(r[0]) for r in cur.fetchall()}
                        for stale in old-live_keys[table]:
                            cur.execute(f'DELETE FROM `{table}` WHERE `{primary}`=%s',(stale,))
                    for key,row in data[table].items():
                        record=dict(row)
                        if table=='challenges':
                            record['_key']=key
                        values=_extra(table,record)
                        values['app_data']=_json(mirror_rows['users'][key] if table=='users' else row)
                        sql_key=values[primary]
                        if table=='blocks':
                            cur.execute(f'SELECT app_data FROM `{table}` WHERE `{primary}`=%s',(sql_key,))
                            old=cur.fetchone()
                            if old:
                                if clean(_unjson(old[0]))!=clean(row):
                                    raise Conflict()
                                continue
                        columns=list(values)
                        placeholders=','.join(['%s']*len(columns))
                        updates=','.join(f'`{col}`=VALUES(`{col}`)' for col in columns if col!=primary)
                        statement=f'INSERT INTO `{table}` ({",".join(f"`{c}`" for c in columns)}) VALUES ({placeholders}) ON DUPLICATE KEY UPDATE {updates}'
                        cur.execute(statement,tuple(values[c] for c in columns))

                for table in FINANCE_TABLES[1:]:
                    for key,row in data[table].items():
                        cur.execute(f'INSERT INTO `{table}` (row_key,user_id,app_data) VALUES (%s,%s,%s) '
                                    'ON DUPLICATE KEY UPDATE app_data=VALUES(app_data)',
                                    (key,row['uid'],_json(row)))

                # Same revision lock and transaction as account and lending operations.
                for table,primary in CHAT_KEYS.items():
                    cur.execute(f'SELECT `{primary}`,app_data FROM `{table}`')
                    existing={str(key):_unjson(payload) for key,payload in cur.fetchall()}
                    for row in data[table].values():
                        old=existing.get(str(row['id']))
                        if old is not None and clean(old)==clean(row):
                            continue
                        values=_chat_columns(table,row)
                        values['app_data']=_json(row)
                        columns=list(values)
                        if old is None:
                            cur.execute(f'INSERT INTO `{table}` ({columns_sql(columns)}) VALUES ({",".join(["%s"]*len(columns))})',tuple(values.values()))
                        else:
                            mutable={'conversations':['updated_at','conversation_status'],'messages':['delivered_at','read_at','message_status'],
                                     'chat_notifications':['delivery_status','updated_at'],'chat_audit':[]}[table]
                            if not mutable:
                                raise Conflict()
                            columns=mutable+['app_data']
                            cur.execute(f'UPDATE `{table}` SET '+','.join(f'`{c}`=%s' for c in columns)+f' WHERE `{primary}`=%s',tuple(values[c] for c in columns)+(row['id'],))

                if tag is not None:
                    cur.execute('UPDATE application_state SET revision=%s,state=%s WHERE id=1 AND revision=%s',
                                (new_revision,mirror,tag))
                    if cur.rowcount!=1:
                        raise Conflict()
                conn.commit();cur.close()
        except Conflict:
            raise
        except self.connector.IntegrityError:
            raise Conflict() from None
        except self.connector.Error as exc:
            raise Unavailable('Could not commit the MySQL transaction.') from exc
