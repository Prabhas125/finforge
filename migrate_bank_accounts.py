"""Convert the existing demo bank table in place. Stop the app before running."""
from database import BASE, Store, atomic_file, config, location
from finance import BANK_FIELDS, LENDING_FINANCIALS, LENDER_FIELDS, existing_account, seed_accounts
from mysql_store import BANK_DATA_COLUMNS, MySQL, _json, _unjson, columns_sql


def linked_rows(cursor):
    cursor.execute('SELECT id,app_data FROM users')
    users={uid:_unjson(payload) for uid,payload in cursor.fetchall()}
    cursor.execute('SELECT user_id,app_data FROM lender_profiles')
    lending={uid:_unjson(payload) for uid,payload in cursor.fetchall()}
    cursor.execute('SELECT row_key,user_id,app_data FROM bank_accounts')
    legacy={}
    for key,uid,payload in cursor.fetchall():
        if uid in legacy or uid not in users:
            raise SystemExit('Legacy bank ownership is ambiguous. No bank records were converted.')
        legacy[uid]=(key,_unjson(payload))
    rows=[]
    for uid,user in users.items():
        if user['role']=='admin' and uid not in legacy:
            continue
        key,old=legacy.get(uid,('k'+uid,None))
        rows.append((uid,key,existing_account(user,old,lending.get(uid))))
    if len({row['account_number'].casefold() for _,_,row in rows})!=len(rows):
        raise SystemExit('Duplicate synthetic account numbers found. Resolve ownership before migrating.')
    return rows


def migrate(env):
    if env.get('DATABASE_MODE')!='mysql':
        raise SystemExit('Configure MySQL before migrating bank accounts.')
    adapter=MySQL(env,require_app_data=False)
    with adapter._connect() as connection, connection.cursor() as cursor:
        cursor.execute('SHOW COLUMNS FROM bank_accounts')
        bank_columns={row[0] for row in cursor.fetchall()}
        cursor.execute('SHOW COLUMNS FROM users')
        user_columns={row[0] for row in cursor.fetchall()}
        legacy='row_key' in bank_columns
        if legacy:
            rows=linked_rows(cursor)
            backup=BASE/'runtime'/f'bank-migration-before-{adapter.database}.json'
            if not backup.exists():
                snapshot={}
                for table in ('bank_accounts','lender_profiles'):
                    cursor.execute(f'SELECT row_key,user_id,app_data FROM `{table}`')
                    snapshot[table]=[dict(key=key,uid=uid,data=_unjson(payload))
                                     for key,uid,payload in cursor.fetchall()]
                atomic_file(backup,_json(snapshot).encode('utf-8'))
            bank_types=dict(account_number='VARCHAR(65)',bank_id='VARCHAR(50)',kind='VARCHAR(20)',summary='VARCHAR(255)',
                            **dict.fromkeys((*BANK_FIELDS,*LENDING_FINANCIALS),'BIGINT'))
            for field,sql_type in bank_types.items():
                if field not in bank_columns:
                    cursor.execute(f'ALTER TABLE bank_accounts ADD COLUMN `{field}` {sql_type} NULL')
        for field,sql_type in [('account_number','VARCHAR(65)'),('bank_id','VARCHAR(50)')]:
            if field not in user_columns:
                cursor.execute(f'ALTER TABLE users ADD COLUMN `{field}` {sql_type} NULL')

        if legacy:
            columns=columns_sql(BANK_DATA_COLUMNS)
            placeholders=','.join(['%s']*len(BANK_DATA_COLUMNS))
            updates=','.join(f'`{col}`=VALUES(`{col}`)' for col in BANK_DATA_COLUMNS)
            for uid,key,row in rows:
                cursor.execute(f'INSERT INTO bank_accounts (row_key,user_id,app_data,{columns}) '
                               f'VALUES (%s,%s,%s,{placeholders}) ON DUPLICATE KEY UPDATE {updates}',
                               (key,uid,_json(row),*(row[col] for col in BANK_DATA_COLUMNS)))
                cursor.execute('UPDATE users SET account_number=%s,bank_id=%s WHERE id=%s',
                               (row['account_number'],row['bank_id'],uid))
            cursor.execute('SELECT COUNT(*) FROM bank_accounts WHERE account_number IS NULL OR bank_id IS NULL')
            if cursor.fetchone()[0]:
                raise SystemExit('Some bank records could not be linked. The conversion was rolled back.')
            connection.commit()
            cursor.execute("SELECT CONSTRAINT_NAME FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE "
                           "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='bank_accounts' "
                           "AND COLUMN_NAME='user_id' AND REFERENCED_TABLE_NAME='users'")
            drop_fks=['DROP FOREIGN KEY `'+row[0].replace('`','``')+'`' for row in cursor.fetchall()]
            required=[f'MODIFY COLUMN `{field}` {typ} NOT NULL' for field,typ in bank_types.items()]
            cursor.execute('ALTER TABLE bank_accounts '+','.join([
                *drop_fks,'DROP PRIMARY KEY',*required,'ADD PRIMARY KEY (account_number)',
                'DROP COLUMN row_key','DROP COLUMN user_id','DROP COLUMN app_data']))
            print('Converted',len(rows),'existing demo account links.')

        cursor.execute("SELECT CONSTRAINT_NAME FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS "
                       "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users'")
        constraints={row[0] for row in cursor.fetchall()}
        if 'uq_users_bank_account' not in constraints:
            cursor.execute('ALTER TABLE users ADD CONSTRAINT uq_users_bank_account UNIQUE (account_number)')
        if 'fk_users_bank_account' not in constraints:
            cursor.execute('ALTER TABLE users ADD CONSTRAINT fk_users_bank_account '
                           'FOREIGN KEY (account_number) REFERENCES bank_accounts(account_number)')
        cursor.execute('SELECT row_key,user_id,app_data FROM lender_profiles')
        for key,uid,payload in cursor.fetchall():
            row=_unjson(payload)
            preferences=dict(uid=uid,**{field:row.get(field,default) for field,default in LENDER_FIELDS.items()})
            cursor.execute('UPDATE lender_profiles SET app_data=%s WHERE row_key=%s',(_json(preferences),key))
        connection.commit()

    state=Store(location(env),env).begin()
    if not state.empty:
        seed_accounts(state)
        state.commit()
    print('Account-number schema and synthetic registry are ready.')


if __name__=='__main__':
    migrate(config())
