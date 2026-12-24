from pathlib import Path
import uuid

from script.import_catalog import import_catalog
from script.make_sample_data import generate


def test_catalog_import_is_repeatable(app,db,tmp_path):
    source = tmp_path/'sample.db'
    assert generate(source,3) == 3
    suffix = uuid.uuid4().hex
    service = app.extensions['bookstore']
    args = (service,source,'import_'+suffix,'password','import_store_'+suffix)
    assert import_catalog(*args) == {'imported':3,'already_listed':0}
    assert import_catalog(*args) == {'imported':0,'already_listed':3}
    with db.pool.connection() as conn:
        assert conn.execute('SELECT count(*) AS n FROM inventory WHERE store_id=%s',
                            ('import_store_'+suffix,)).fetchone()['n'] == 3
        assert conn.execute('SELECT count(*) AS n FROM sessions WHERE user_id=%s',
                            ('import_'+suffix,)).fetchone()['n'] == 0
