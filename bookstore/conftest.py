"""One isolated PostgreSQL schema, shared by original HTTP tests and extension tests."""
import random
import threading
import uuid

import pytest
from psycopg import sql
from werkzeug.serving import make_server

from be.app import create_app
from be.db import Database
from be.worker import ExpiryWorker


@pytest.fixture(scope='session')
def db():
    database = Database(schema='test_' + uuid.uuid4().hex)
    database.initialize()
    yield database
    with database.pool.connection() as conn:
        conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(database.schema)))
    database.close()


@pytest.fixture(scope='session')
def app(db):
    app = create_app(db)
    app.config['TESTING'] = True
    return app


@pytest.fixture(scope='session', autouse=True)
def http_backend(app):
    from fe import conf
    random.seed(20261221)
    server = make_server('127.0.0.1', 0, app, threaded=True)
    conf.URL = f'http://127.0.0.1:{server.server_port}/'
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    worker = ExpiryWorker(app.extensions['bookstore'], interval=0.25)
    thread.start()
    worker.start()
    yield server
    worker.stop()
    server.shutdown()
    thread.join(timeout=10)
    server.server_close()


@pytest.fixture
def client(app):
    return app.test_client()
