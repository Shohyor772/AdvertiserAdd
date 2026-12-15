"""Optional local Redis via Ubuntu WSL, with a fallback for laptops without WSL."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

from redis import Redis, RedisError

ROOT = Path(__file__).resolve().parents[1]
REDIS = ROOT / '.local' / 'redis'


def cache_url():
    if not (REDIS / 'usr/bin/redis-check-rdb').exists() or sys.platform != 'win32':
        return None
    config = REDIS / 'local.conf'
    if not config.exists():
        config.write_text('bind 127.0.0.1\nport 16379\nsave ""\nappendonly no\n'
                          'maxmemory 64mb\nmaxmemory-policy allkeys-lru\n'
                          f'requirepass {secrets.token_hex(32)}\n', encoding='ascii')
    password = config.read_text(encoding='ascii').split('requirepass ')[1].strip()
    url = f'redis://:{password}@127.0.0.1:16379/0'
    client = Redis.from_url(url, socket_connect_timeout=.3, socket_timeout=.5)
    try:
        if client.ping():
            return url
    except RedisError:
        pass
    with (REDIS / 'server.log').open('a') as log:
        process = subprocess.Popen([
            'wsl.exe', '-d', 'Ubuntu', '--exec', 'env', 'LD_LIBRARY_PATH=./usr/lib/x86_64-linux-gnu',
            './usr/bin/redis-server', 'local.conf',
        ], cwd=REDIS, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(12):
        time.sleep(.3)
        try:
            if client.ping():
                return url
        except RedisError:
            if process.poll() is not None:
                break
    return None


if __name__ == '__main__':
    env = os.environ.copy()
    try:
        url = cache_url()
    except (OSError, RedisError):
        url = None
    if url:
        env.update(REDIS_URL=url, USE_REDIS='true', USE_CELERY='false')
        print('Cache: local Redis', flush=True)
    else:
        print('Portable Redis unavailable. Using Django cache settings.', flush=True)
    command = ['runserver', '127.0.0.1:8000']
    if '--https' in sys.argv:
        env.update(PUBLIC_URL='https://127.0.0.1:8443', LOCAL_HTTPS='true')
        command = ['runhttps', '127.0.0.1:8443']
    try:
        sys.exit(subprocess.call([sys.executable, '-u', 'manage.py', *command, '--noreload'], cwd=ROOT, env=env))
    except KeyboardInterrupt:
        pass
