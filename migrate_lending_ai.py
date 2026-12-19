"""Add finance tables to the existing schema. Run with the server stopped."""
from database import config
from migrate_bank_accounts import migrate as migrate_accounts
from mysql_store import FINANCE_TABLES, MySQL


def migrate(env):
    if env.get('DATABASE_MODE') != 'mysql':
        raise SystemExit('Select MySQL in the private runtime settings first.')
    db = MySQL(env, require_app_data=False)
    with db._connect() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT COLUMN_TYPE,COLLATION_NAME FROM INFORMATION_SCHEMA.COLUMNS "
                       "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='users' AND COLUMN_NAME='id'")
        field=cursor.fetchone()
        if field != ('varchar(50)','utf8mb4_unicode_ci'):
            raise SystemExit('Unexpected users.id definition. Inspect the database before applying this migration.')
        for table in FINANCE_TABLES:
            cursor.execute(f"""CREATE TABLE IF NOT EXISTS `{table}` (
                row_key VARCHAR(65) NOT NULL PRIMARY KEY,
                user_id VARCHAR(50) NOT NULL,
                app_data JSON NOT NULL,
                INDEX (user_id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")
        conn.commit()
    migrate_accounts(env)


if __name__=='__main__':
    migrate(config())
    print('Finance tables are ready.')
