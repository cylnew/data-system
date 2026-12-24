"""Dedicated local PostgreSQL cluster; never touches the system service or its data."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT.parent / '.runtime'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['start', 'stop', 'status'])
    parser.add_argument('--pg-bin', default=os.getenv('PG_BIN', r'D:\postgreSQL\14\bin'))
    parser.add_argument('--port', type=int, default=55432)
    args = parser.parse_args()
    binary = Path(args.pg_bin)
    if not (binary / ('pg_ctl.exe' if os.name == 'nt' else 'pg_ctl')).exists():
        found = shutil.which('pg_ctl')
        if not found:
            parser.error('PostgreSQL not found; supply --pg-bin')
        binary = Path(found).parent
    RUNTIME.mkdir(exist_ok=True)
    data = RUNTIME / 'pgdata'
    ctl = str(binary / 'pg_ctl')
    if args.action != 'start':
        command = [ctl, '-D', str(data), args.action]
        if args.action == 'stop':
            command += ['-m', 'fast', '-w']
        return subprocess.call(command)
    if not (data / 'PG_VERSION').exists():
        password = secrets.token_urlsafe(32)
        pwfile = RUNTIME / 'init-password'
        pwfile.write_text(password, encoding='utf-8')
        try:
            subprocess.run([str(binary / 'initdb'), '-D', str(data), '-U', 'bookstore',
                            '--encoding=UTF8', '--locale=C', '--auth=scram-sha-256',
                            '--pwfile', str(pwfile)], check=True)
        finally:
            pwfile.unlink(missing_ok=True)
        (ROOT / '.env').write_text(
            f'DATABASE_URL=postgresql://bookstore:{password}@127.0.0.1:{args.port}/postgres\n',
            encoding='utf-8')
    elif not (ROOT / '.env').exists():
        parser.error('Existing cluster has no .env; restore its credentials instead of resetting data')
    status = subprocess.run([ctl, '-D', str(data), 'status'], capture_output=True)
    if status.returncode != 0:
        subprocess.run([ctl, '-D', str(data), '-l', str(RUNTIME / 'postgres.log'),
                        '-o', f'-h 127.0.0.1 -p {args.port}', '-w', 'start'], check=True)
    print(f'Local PostgreSQL ready on 127.0.0.1:{args.port}; credentials in bookstore/.env')
    return 0


if __name__ == '__main__':
    sys.exit(main())
