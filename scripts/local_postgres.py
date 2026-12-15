"""Start the private loopback cluster. The explicit --init option imports SQLite once."""
import os
from pathlib import Path
import secrets
import subprocess
import sys

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / '.local'
BIN = LOCAL / 'pgsql' / 'bin'
DATA = LOCAL / 'pgdata'
PORT = '55432'


def tool(name, *args, **kwargs):
    return subprocess.run([str(BIN / name), *args], check=True, **kwargs)


def start():
    if subprocess.run([str(BIN / 'pg_ctl'), '-D', DATA, 'status'], stdout=subprocess.DEVNULL).returncode:
        tool('pg_ctl', '-D', DATA, '-l', LOCAL / 'postgres.log', '-w', 'start')


def initialize():
    env_file = ROOT / '.env'
    if DATA.exists() or dotenv_values(env_file).get('POSTGRES_HOST') or os.getenv('POSTGRES_HOST'):
        sys.exit('Existing PostgreSQL configuration. Refusing to replace it.')
    if not (ROOT / 'db.sqlite3').is_file():
        sys.exit('Expected an existing migrated db.sqlite3')
    admin = LOCAL / 'admin.key'
    with admin.open('x', encoding='ascii') as f:
        f.write(secrets.token_urlsafe(40))
    tool('initdb', '-D', DATA, '-U', 'postgres', '--encoding=UTF8', '--locale=C',
         '--auth=scram-sha-256', '--pwfile', admin)
    with (DATA / 'postgresql.conf').open('a', encoding='ascii') as f:
        f.write(f"\nlisten_addresses='127.0.0.1'\nport={PORT}\n")
    start()
    password = secrets.token_urlsafe(40)
    with psycopg.connect(host='127.0.0.1', port=PORT, dbname='postgres', user='postgres',
                         password=admin.read_text(), autocommit=True) as db:
        db.execute(psycopg.sql.SQL('CREATE ROLE marketplace LOGIN CREATEDB PASSWORD {}')
                   .format(psycopg.sql.Literal(password)))
        db.execute("CREATE DATABASE marketplace OWNER marketplace LOCALE_PROVIDER icu ICU_LOCALE 'ru' TEMPLATE template0")
    config = dict(POSTGRES_HOST='127.0.0.1', POSTGRES_PORT=PORT, POSTGRES_DB='marketplace',
                  POSTGRES_USER='marketplace', POSTGRES_PASSWORD=password, PG_BIN=BIN.as_posix())
    manage = [sys.executable, str(ROOT / 'manage.py')]
    env = {**os.environ, **config}
    (LOCAL / 'postgres.env').write_text(''.join(f'{k}={v}\n' for k, v in config.items()))
    snapshot = subprocess.check_output([*manage, 'backup_database'], text=True).strip().splitlines()[-1]
    subprocess.run([*manage, 'import_sqlite', snapshot], env=env, check=True)
    subprocess.run([*manage, 'backup_database'], env=env, check=True)
    original = env_file.read_text(encoding='utf-8')
    (LOCAL / 'before-postgres.env').write_text(original, encoding='utf-8')
    lines = [line for line in original.splitlines() if line.partition('=')[0].strip() not in config]
    updated = LOCAL / 'updated.env'
    updated.write_text('\n'.join(lines) + '\n' + (LOCAL / 'postgres.env').read_text(), encoding='utf-8')
    updated.replace(env_file)


if __name__ == '__main__':
    if sys.argv[1:] == ['--init']:
        initialize()
    elif DATA.is_dir() and dotenv_values(ROOT / '.env').get('PG_BIN') == BIN.as_posix():
        start()
