from concurrent.futures import ThreadPoolExecutor
import threading

import requests

from fe import conf


def parallel_posts(calls):
    barrier = threading.Barrier(len(calls))
    def run(call):
        url, data, token = call
        barrier.wait(timeout=10)
        response = requests.post(conf.URL + url, json=data, headers={'token':token}, timeout=20)
        return response.status_code, response.json()
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(run, calls))


def test_no_overselling(world, db):
    buyer = world['buyer']
    data = {'user_id':buyer['user_id'],'store_id':world['store_id'],
            'books':[{'id':world['book_id'],'count':1}]}
    results = parallel_posts([('buyer/new_order',data,buyer['token'])] * 20)
    codes = [code for code, _ in results]
    assert codes.count(200) == 10 and codes.count(517) == 10
    with db.pool.connection() as conn:
        assert conn.execute('SELECT stock_level FROM inventory WHERE store_id=%s',
                            (world['store_id'],)).fetchone()['stock_level'] == 0
        assert conn.execute('SELECT count(*) AS n FROM orders WHERE store_id=%s',
                            (world['store_id'],)).fetchone()['n'] == 10


def test_concurrent_duplicate_payment(api, world, order, db):
    buyer, seller = world['buyer'], world['seller']
    data = {'user_id':buyer['user_id'],'password':'password','order_id':order}
    api('/buyer/add_funds', {**data,'add_value':1000})
    results = parallel_posts([('buyer/payment',data,buyer['token'])] * 8)
    codes = [code for code, _ in results]
    assert codes.count(200) == 1 and codes.count(409) == 7
    with db.pool.connection() as conn:
        rows = conn.execute('SELECT balance FROM users WHERE user_id=ANY(%s)',
                            ([buyer['user_id'],seller['user_id']],)).fetchall()
        assert sorted(row['balance'] for row in rows) == [500,500]
        assert conn.execute('SELECT count(*) AS n FROM wallet_entries WHERE order_id=%s',
                            (order,)).fetchone()['n'] == 2


def test_payment_cancel_race(api, world, order, db):
    buyer = world['buyer']
    data = {'user_id':buyer['user_id'],'password':'password','order_id':order}
    api('/buyer/add_funds', {**data,'add_value':1000})
    results = parallel_posts([('buyer/payment',data,buyer['token']),
                              ('buyer/cancel_order',data,buyer['token'])])
    assert sorted(code for code, _ in results) == [200,409]
    with db.pool.connection() as conn:
        status = conn.execute('SELECT status FROM orders WHERE order_id=%s',(order,)).fetchone()['status']
        stock = conn.execute('SELECT stock_level FROM inventory WHERE store_id=%s',
                             (world['store_id'],)).fetchone()['stock_level']
        balance = conn.execute('SELECT balance FROM users WHERE user_id=%s',
                               (buyer['user_id'],)).fetchone()['balance']
        assert (status,stock,balance) in [('paid',8,500),('cancelled',10,1000)]


def test_concurrent_cancellation_exactly_once(world, order, db):
    buyer = world['buyer']
    data = {'user_id':buyer['user_id'],'order_id':order}
    codes = [code for code, _ in parallel_posts([('buyer/cancel_order',data,buyer['token'])]*8)]
    assert codes.count(200) == 1 and codes.count(409) == 7
    with db.pool.connection() as conn:
        assert conn.execute('SELECT stock_level FROM inventory WHERE store_id=%s',
                            (world['store_id'],)).fetchone()['stock_level'] == 10
