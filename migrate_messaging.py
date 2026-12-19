"""Idempotent additive communication migration, also run at MySQL startup."""
from pathlib import Path
import re


def migrate(cursor):
    script=Path(__file__).with_name('messaging_schema.sql').read_text(encoding='utf-8')
    for statement in script.split(';'):
        if statement.strip():
            cursor.execute(statement)
    cursor.execute("SHOW COLUMNS FROM users LIKE 'email'")
    column=cursor.fetchone()
    if column and column[1].lower()=='varchar(150)':
        nullable='NULL' if column[2]=='YES' else 'NOT NULL'
        cursor.execute(f'ALTER TABLE users MODIFY COLUMN email VARCHAR(254) {nullable}')
    # The initial comparison used the database collation. Use byte ordering
    # instead, matching Python's canonical order even for IDs with underscores.
    cursor.execute("""SELECT t.CONSTRAINT_NAME,c.CHECK_CLAUSE
        FROM information_schema.TABLE_CONSTRAINTS t
        JOIN information_schema.CHECK_CONSTRAINTS c ON c.CONSTRAINT_SCHEMA=t.CONSTRAINT_SCHEMA AND c.CONSTRAINT_NAME=t.CONSTRAINT_NAME
        WHERE t.TABLE_SCHEMA=DATABASE() AND t.TABLE_NAME='conversations' AND t.CONSTRAINT_TYPE='CHECK'""")
    checks=cursor.fetchall()
    if not any(name=='ck_conversation_order_bytes' for name,_ in checks):
        legacy=[name for name,clause in checks if re.sub(r'[\s`()]+','',clause).lower()=='participant_one_id<participant_two_id']
        if any(not re.fullmatch('[A-Za-z0-9_]+',name) for name in legacy):
            raise ValueError('Review existing conversation constraints before migration.')
        drops=''.join(f'DROP CHECK `{name}`, ' for name in legacy)
        cursor.execute('ALTER TABLE conversations '+drops+'ADD CONSTRAINT ck_conversation_order_bytes CHECK (CAST(participant_one_id AS BINARY) < CAST(participant_two_id AS BINARY))')


if __name__=='__main__':
    from database import config
    from mysql_store import MySQL
    env=config()
    if env.get('DATABASE_MODE')!='mysql':
        raise SystemExit('Select MySQL mode before running this migration.')
    backend=MySQL(env)
    print('Communication tables ready. Existing lending records preserved.')
