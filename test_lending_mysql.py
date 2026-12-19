"""Opt-in integration test. Clone table definitions into an empty scratch schema."""
import secrets
import unittest

import mysql.connector

from database import config
from mysql_store import FINANCE_TABLES, PRIMARY_KEYS, MySQL
from test_lending_upgrade import LendingUpgrade


def run():
    env=config()
    if env.get('DATABASE_MODE')!='mysql':
        raise SystemExit('Configure MySQL before running this integration check.')
    source=MySQL(env)
    scratch='finforge_test_'+secrets.token_hex(8)
    with source._connect() as connection, connection.cursor() as cursor:
        definitions=[]
        for table in ('bank_accounts',*PRIMARY_KEYS,'application_state',*FINANCE_TABLES[1:]):
            cursor.execute(f'SHOW CREATE TABLE `{table}`')
            definitions.append(cursor.fetchone()[1])
        cursor.execute(f'CREATE DATABASE `{scratch}`')
        try:
            with mysql.connector.connect(host=source.host,port=source.port,user=source.user,
                    password=source.password,database=scratch,connection_timeout=6) as target, target.cursor() as schema:
                for definition in definitions:
                    schema.execute(definition)
            LendingUpgrade.settings=dict(env,MYSQL_DATABASE=scratch,OTP_TRANSPORT='local',
                                         GEMINI_API_KEY='test-provider-key')
            result=unittest.TextTestRunner(verbosity=2).run(
                unittest.TestSuite([LendingUpgrade('test_individual_and_business_loans'),
                                    LendingUpgrade('test_registration_account_link_and_model_inputs')]))
        finally:
            # The name is generated here and refers only to the scratch database created above.
            cursor.execute(f'DROP DATABASE `{scratch}`')
    return result.wasSuccessful()


if __name__=='__main__':
    raise SystemExit(0 if run() else 1)
