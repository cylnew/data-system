"""Connection ownership and explicit transactional boundaries."""
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')


class Database:
    def __init__(self, dsn=None, schema='public'):
        if not re.fullmatch(r'[a-z][a-z0-9_]*', schema):
            raise ValueError('Invalid schema name')
        dsn = dsn or os.environ.get('DATABASE_URL')
        if not dsn:
            raise RuntimeError('Set DATABASE_URL or run script/local_db.py start first')
        self.schema = schema
        self.pool = ConnectionPool(
            dsn, min_size=1, max_size=16, timeout=15, open=True,
            kwargs={'row_factory': dict_row, 'options': f'-c search_path={schema},public'},
        )
        self.pool.wait(timeout=15)

    def initialize(self):
        with self.pool.connection() as conn:
            conn.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(self.schema)))
            conn.execute((ROOT / 'be/schema.sql').read_text(encoding='utf-8'))

    def close(self):
        self.pool.close()
