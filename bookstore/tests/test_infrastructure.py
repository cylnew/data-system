import threading

import pytest
from psycopg import OperationalError

from be.db import Database
from be.worker import ExpiryWorker


def test_database_configuration_errors(monkeypatch):
    with pytest.raises(ValueError):
        Database(schema='public; DROP TABLE users')
    monkeypatch.delenv('DATABASE_URL',raising=False)
    with pytest.raises(RuntimeError,match='DATABASE_URL'):
        Database()


def test_unavailable_database_returns_json(client,db,monkeypatch):
    def unavailable():
        raise OperationalError('temporary outage')
    with monkeypatch.context() as patch:
        patch.setattr(db.pool,'connection',unavailable)
        response = client.get('/health')
        assert response.status_code == 503
        assert response.get_json()['message'].startswith('Database temporarily')
    assert client.get('/health').status_code == 200


def test_worker_recovers_after_transient_failure():
    recovered = threading.Event()
    class Service:
        attempts = 0
        def expire_due(self):
            self.attempts += 1
            if self.attempts == 1:
                raise OperationalError('temporary outage')
            recovered.set()
    worker = ExpiryWorker(Service(),interval=0.01)
    worker.start()
    try:
        assert recovered.wait(timeout=2)
    finally:
        worker.stop()
    assert not worker.thread.is_alive()
