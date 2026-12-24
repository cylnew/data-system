"""Independent HTTP benchmark with success assertions, raw timings and PostgreSQL plans."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import threading
import time
import uuid

import requests
from psycopg import sql
from werkzeug.serving import make_server, WSGIRequestHandler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from be.app import create_app
from be.db import Database

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(WSGIRequestHandler):
    def log_request(self, *args, **kwargs):
        pass


def main():
    db = Database(schema='bench_' + uuid.uuid4().hex)
    app = create_app(db)
    service = app.extensions['bookstore']
    server = make_server('127.0.0.1',0,app,threaded=True,request_handler=QuietHandler)
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}'
    try:
        for uid in ('seller','buyer'):
            service.register({'user_id':uid,'password':'benchmark-only-password'})
        token = service.login({'user_id':'seller','password':'benchmark-only-password','terminal':'bench'})['token']
        service.create_store({'user_id':'seller','store_id':'bench_store'},token)
        service.add_book({'user_id':'seller','store_id':'bench_store','stock_level':10000,
                          'book_info':{'id':'bench_book','title':'数据库事务','price':10}},token)
        buyer_token = service.login({'user_id':'buyer','password':'benchmark-only-password','terminal':'bench'})['token']
        service.add_funds({'user_id':'buyer','password':'benchmark-only-password','add_value':100000})
        def lifecycle(_):
            start = time.perf_counter()
            response = requests.post(url+'/buyer/new_order',headers={'token':buyer_token},
                json={'user_id':'buyer','store_id':'bench_store','books':[{'id':'bench_book','count':1}]},timeout=30)
            assert response.status_code == 200, response.text
            oid = response.json()['order_id']
            ordered = time.perf_counter()
            response = requests.post(url+'/buyer/payment',
                json={'user_id':'buyer','password':'benchmark-only-password','order_id':oid},timeout=30)
            assert response.status_code == 200, response.text
            paid = time.perf_counter()
            return {'order_id':oid,'new_order_ms':(ordered-start)*1000,'payment_ms':(paid-ordered)*1000}
        concurrency, count = 4, 40
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            samples = list(pool.map(lifecycle,range(count)))
        elapsed = time.perf_counter()-start
        with db.pool.connection() as conn:
            balance = conn.execute('SELECT user_id,balance FROM users ORDER BY user_id').fetchall()
            states = conn.execute('SELECT status,count(*) AS count FROM orders GROUP BY status').fetchall()
            assert states == [{'status':'paid','count':count}]
            assert balance == [{'user_id':'buyer','balance':100000-count*10},
                               {'user_id':'seller','balance':count*10}]
            version = conn.execute('SELECT version() AS version').fetchone()['version']
            # Large synthetic search corpus only in this disposable schema; no forced planner hints.
            conn.execute('''INSERT INTO books(book_id,title,search_title,search_tags,search_content,search_intro,search_all)
                SELECT 'plan_'||g, 'synthetic title '||g, to_tsvector('simple','topic'||g),
                       ''::tsvector,''::tsvector,''::tsvector,to_tsvector('simple','topic'||g)
                FROM generate_series(1,20000) g''')
        with db.pool.connection() as conn:
            conn.autocommit = True
            conn.execute('VACUUM ANALYZE books')
            conn.autocommit = False
            plan = conn.execute("EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) SELECT book_id FROM books WHERE search_all @@ plainto_tsquery('simple','topic19999')").fetchone()['QUERY PLAN']
        def metrics(field):
            values = sorted(row[field] for row in samples)
            return {'mean_ms':statistics.mean(values),'p95_ms':values[int(0.95*(len(values)-1))]}
        result = {'measured_at':datetime.now(timezone.utc).isoformat(),'python':sys.version,
                  'postgresql':version,'workload':'real HTTP create+pay; 1 store, 1 book, 1 shared buyer',
                  'concurrency':concurrency,'successful_order_payment_pairs':count,
                  'elapsed_seconds':elapsed,'pairs_per_second':count/elapsed,
                  'new_order':metrics('new_order_ms'),'payment':metrics('payment_ms'),
                  'final_balances':balance,'raw_samples':samples,
                  'search_corpus_rows':20001,'search_plan':plan}
        output = ROOT/'reports/benchmark.json'
        output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({key:value for key,value in result.items() if key not in ('raw_samples','search_plan')},ensure_ascii=True,indent=2))
    finally:
        server.shutdown()
        thread.join(timeout=10)
        server.server_close()
        with db.pool.connection() as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(db.schema)))
        db.close()


if __name__ == '__main__':
    main()
