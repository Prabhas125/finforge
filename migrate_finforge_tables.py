"""Safely backfill app_data in the existing finforge tables from the checked snapshot."""
import json

from database import config
from mysql_store import PRIMARY_KEYS, MySQL


ADDITIONS={
    'loans':{'income':'BIGINT NULL','employment':'VARCHAR(100) NULL','ifsc':'VARCHAR(20) NULL',
             'risk':'JSON NULL','chosen':'BIGINT NULL','paid':'BIGINT NOT NULL DEFAULT 0',
             'total':'BIGINT NOT NULL DEFAULT 0','funded':'DATETIME NULL'},
    'offers':{'reason':'TEXT NULL','terms':'TEXT NULL'},
    'routes':{'lender_id':'VARCHAR(50) NULL'},
    'attempts':{'bucket':'VARCHAR(200) NULL','stamp':'BIGINT NULL'},
    'sessions':{'csrf':'VARCHAR(100) NULL'},
    'transfers':{'kind':'VARCHAR(30) NULL','reference':'VARCHAR(100) NULL'},
    'challenges':{'purpose':'VARCHAR(20) NULL','issued':'BIGINT NULL','expires':'BIGINT NULL',
                  'attempts':'INT NOT NULL DEFAULT 0','data':'LONGTEXT NULL',
                  'destination':'CHAR(64) NULL','signature':'CHAR(64) NULL'},
}
COMPARE={
    'users':('id','role','status','email','password','activated'),
    'blocks':('height','hash','previous','actor','event','signature'),
    'documents':('id','cid','name','owner','lender'),
    'notices':('id','uid','message','seen','mail'),
    'products':('category','enabled'),
}


def decode(value):
    if isinstance(value,(dict,list)):
        return value
    return json.loads(value) if isinstance(value,(str,bytes,bytearray)) else value


env=config()
if env.get('DATABASE_MODE')!='mysql' or env.get('MYSQL_DATABASE','finforge')!='finforge':
    raise SystemExit('Configure DATABASE_MODE=mysql and MYSQL_DATABASE=finforge first.')
store=MySQL(env,require_app_data=False)
with store._connect() as conn:
    cur=conn.cursor(dictionary=True)
    cur.execute('SELECT revision,state FROM application_state WHERE id=1')
    snapshot=cur.fetchone()
    if not snapshot:
        raise SystemExit('No existing application_state snapshot is available for a safe backfill.')
    state=decode(snapshot['state'])
    if not isinstance(state,dict) or state.get('schema')!=2:
        raise SystemExit('The existing snapshot is not a recognized Lendwell database.')

    for table,columns in ADDITIONS.items():
        cur.execute(f'SHOW COLUMNS FROM `{table}`')
        present={row['Field'] for row in cur.fetchall()}
        for column,definition in columns.items():
            if column not in present:
                cur.execute(f'ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}')
    cur.execute("SHOW COLUMNS FROM challenges LIKE 'challenge_id'")
    challenge_id=cur.fetchone()
    if challenge_id and challenge_id['Type'].lower()=='varchar(50)':
        cur.execute('ALTER TABLE challenges MODIFY COLUMN challenge_id VARCHAR(100) NOT NULL')
    for table in PRIMARY_KEYS:
        cur.execute(f'SHOW COLUMNS FROM `{table}`')
        if 'app_data' not in {row['Field'] for row in cur.fetchall()}:
            cur.execute(f'ALTER TABLE `{table}` ADD COLUMN `app_data` JSON NULL')

    # Verify row identity and important existing fields before adding app metadata.
    for table,primary in PRIMARY_KEYS.items():
        expected=state.get(table,{})
        cur.execute(f'SELECT `{primary}`'+(' ,'+','.join(f'`{c}`' for c in COMPARE[table]) if table in COMPARE else '')+f' FROM `{table}`')
        rows=cur.fetchall()
        actual_keys={str(row[primary]) for row in rows}
        if actual_keys!=set(expected):
            raise SystemExit(f'{table}: database keys differ from the existing checked snapshot; no records were backfilled.')
        for row in rows:
            payload=expected[str(row[primary])]
            for column in COMPARE.get(table,()):
                if row[column]!=payload.get(column):
                    raise SystemExit(f'{table}: existing {column} differs from the checked snapshot; no records were backfilled.')

    # Keep a familiar indexing path for application lookups; indexes are additive.
    indexes={}
    for table,index_name,columns,unique in (
        ('blocks','idx_blocks_height','height',True),('loans','idx_loans_borrower','borrower_id',False),
        ('offers','idx_offers_loan','loan_id',False),('notices','idx_notices_uid_seen','uid,seen',False)):
        cur.execute(f'SHOW INDEX FROM `{table}`')
        present={row['Key_name'] for row in cur.fetchall()}
        if index_name not in present:
            cols=','.join(f'`{c.strip()}`' for c in columns.split(','))
            cur.execute(f'CREATE {"UNIQUE " if unique else ""}INDEX `{index_name}` ON `{table}` ({cols})')

    for table,primary in PRIMARY_KEYS.items():
        for sql_key,payload in state.get(table,{}).items():
            cur.execute(f'UPDATE `{table}` SET app_data=%s WHERE `{primary}`=%s',(json.dumps(payload,separators=(',',':'),ensure_ascii=False),sql_key))
    conn.commit()
    cur.close()
print('Existing table rows preserved; missing workflow columns and app_data metadata added; snapshot identity checks passed.')
