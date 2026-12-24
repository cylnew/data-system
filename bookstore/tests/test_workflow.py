import time

import pytest


def sql_one(db, query, params=()):
    with db.pool.connection() as conn:
        return conn.execute(query, params).fetchone()


def test_full_lifecycle(api, world, order, db):
    buyer, seller, other = (world[key] for key in ('buyer','seller','other'))
    payment = {'user_id': buyer['user_id'], 'password': 'password', 'order_id': order}
    api('/buyer/payment', payment, expected=519)
    api('/buyer/add_funds', {'user_id': buyer['user_id'], 'password': 'password','add_value': 1000})
    api('/buyer/payment', {**payment, 'user_id': other['user_id']}, expected=403)
    api('/seller/ship', {'user_id': seller['user_id'],'order_id': order}, seller['token'], 409)
    api('/buyer/receive', {'user_id': buyer['user_id'],'order_id': order}, buyer['token'], 409)
    api('/buyer/payment', payment)
    api('/buyer/payment', payment, expected=409)
    api('/buyer/cancel_order', {'user_id': buyer['user_id'],'order_id': order}, buyer['token'], 409)
    api('/seller/ship', {'user_id': other['user_id'],'order_id': order}, other['token'], 403)
    api('/seller/ship', {'user_id': seller['user_id'],'order_id': order}, seller['token'])
    api('/seller/ship', {'user_id': seller['user_id'],'order_id': order}, seller['token'], 409)
    api('/buyer/receive', {'user_id': other['user_id'],'order_id': order}, other['token'], 403)
    api('/buyer/receive', {'user_id': buyer['user_id'],'order_id': order}, buyer['token'])
    api('/buyer/receive', {'user_id': buyer['user_id'],'order_id': order}, buyer['token'], 409)
    result = api('/buyer/orders', {'user_id': buyer['user_id'],'status':'received'}, buyer['token'])
    row = result['orders'][0]
    assert result['total'] == 1 and row['order_id'] == order
    assert row['items'][0]['unit_price'] == 250 and row['total_price'] == 500
    assert all(row[key] for key in ('paid_at','shipped_at','received_at'))
    assert api('/seller/orders', {'user_id': seller['user_id']}, seller['token'])['total'] == 1
    assert api('/buyer/orders', {'user_id': other['user_id'],'order_id': order}, other['token'])['total'] == 0
    for user in (buyer, seller):
        assert api('/auth/me', {'user_id': user['user_id']}, user['token'])['balance'] == 500
    assert sql_one(db, 'SELECT sum(amount) AS n FROM wallet_entries WHERE order_id=%s', (order,))['n'] == 0


def test_cancel_exactly_once(api, world, order, db):
    buyer, other = world['buyer'], world['other']
    api('/buyer/cancel_order', {'user_id': other['user_id'],'order_id': order}, other['token'], 403)
    api('/buyer/cancel_order', {'user_id': buyer['user_id'],'order_id': order}, buyer['token'])
    api('/buyer/cancel_order', {'user_id': buyer['user_id'],'order_id': order}, buyer['token'], 409)
    assert sql_one(db, 'SELECT stock_level FROM inventory WHERE store_id=%s', (world['store_id'],))['stock_level'] == 10
    row = api('/buyer/orders', {'user_id': buyer['user_id']}, buyer['token'])['orders'][0]
    assert row['cancel_reason'] == 'buyer' and row['cancelled_at']


def test_background_timeout_without_requests(api, world, order, db):
    with db.pool.connection() as conn:
        conn.execute("UPDATE orders SET expires_at=clock_timestamp()-interval '1 second' WHERE order_id=%s", (order,))
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        row = sql_one(db, 'SELECT status,cancel_reason FROM orders WHERE order_id=%s', (order,))
        if row['status'] == 'cancelled':
            break
        time.sleep(0.02)
    assert row == {'status':'cancelled','cancel_reason':'timeout'}
    assert sql_one(db, 'SELECT stock_level FROM inventory WHERE store_id=%s', (world['store_id'],))['stock_level'] == 10


def test_expired_payment_commits_cancellation(api, world, order, db):
    # Lock the row until the actual payment call obtains it, avoiding background-worker races.
    from be.service import Bookstore
    from concurrent.futures import ThreadPoolExecutor
    buyer = world['buyer']
    service = Bookstore(db)
    with ThreadPoolExecutor(max_workers=1) as executor:
        with db.pool.connection() as conn:
            conn.execute('SELECT 1 FROM orders WHERE order_id=%s FOR UPDATE', (order,))
            future = executor.submit(service.payment, {'user_id': buyer['user_id'],
                                     'password':'password','order_id':order})
            # Ensure password verification has finished and payment is waiting on this lock.
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                waiting = sql_one(db, "SELECT count(*) AS n FROM pg_stat_activity WHERE wait_event_type='Lock'")['n']
                if waiting:
                    break
                time.sleep(0.02)
            assert waiting
            conn.execute("UPDATE orders SET expires_at=clock_timestamp()-interval '1 second' WHERE order_id=%s", (order,))
        assert future.result(timeout=5)[1] == 409
    assert sql_one(db, 'SELECT status FROM orders WHERE order_id=%s', (order,))['status'] == 'cancelled'


def test_atomic_order_rollback_and_duplicate_items(api, world, db):
    buyer = world['buyer']
    data = {'user_id': buyer['user_id'], 'store_id': world['store_id'],
            'books':[{'id':world['book_id'],'count':1},{'id':'zz-missing','count':1}]}
    api('/buyer/new_order', data, buyer['token'], 515)
    assert sql_one(db, 'SELECT stock_level FROM inventory WHERE store_id=%s', (world['store_id'],))['stock_level'] == 10
    data['books'] = [{'id':world['book_id'],'count':2},{'id':world['book_id'],'count':3}]
    oid = api('/buyer/new_order', data, buyer['token'])['order_id']
    item = sql_one(db, 'SELECT * FROM order_items WHERE order_id=%s', (oid,))
    assert item['quantity'] == 5
    assert sql_one(db, 'SELECT stock_level FROM inventory WHERE store_id=%s', (world['store_id'],))['stock_level'] == 5


def test_order_expires_while_payment_waits_for_account(api, world, order, db):
    from be.service import Bookstore
    from concurrent.futures import ThreadPoolExecutor
    buyer = world['buyer']
    api('/buyer/add_funds', {'user_id':buyer['user_id'],'password':'password','add_value':1000})
    with db.pool.connection() as conn:
        conn.execute("UPDATE orders SET expires_at=clock_timestamp()+interval '1.5 seconds' WHERE order_id=%s", (order,))
    with ThreadPoolExecutor(max_workers=1) as executor:
        with db.pool.connection() as conn:
            conn.execute('SELECT 1 FROM users WHERE user_id=%s FOR UPDATE', (buyer['user_id'],))
            future = executor.submit(Bookstore(db).payment,
                {'user_id':buyer['user_id'],'password':'password','order_id':order})
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                expired = sql_one(db, 'SELECT expires_at<=clock_timestamp() AS expired FROM orders WHERE order_id=%s',
                                  (order,))['expired']
                if expired:
                    break
                time.sleep(0.03)
            assert expired
        assert future.result(timeout=5)[1] == 409
    assert sql_one(db, 'SELECT balance FROM users WHERE user_id=%s', (buyer['user_id'],))['balance'] == 1000
    assert sql_one(db, 'SELECT stock_level FROM inventory WHERE store_id=%s', (world['store_id'],))['stock_level'] == 10


def test_history_pagination_and_price_snapshot(api, world, order, db):
    buyer = world['buyer']
    with db.pool.connection() as conn:
        conn.execute('UPDATE inventory SET price=999 WHERE store_id=%s', (world['store_id'],))
    data = {'user_id':buyer['user_id'],'store_id':world['store_id'],'books':[{'id':world['book_id'],'count':1}]}
    second = api('/buyer/new_order', data, buyer['token'])['order_id']
    page1 = api('/buyer/orders', {'user_id':buyer['user_id'],'page_size':1}, buyer['token'])
    page2 = api('/buyer/orders', {'user_id':buyer['user_id'],'page_size':1,'page':2}, buyer['token'])
    assert page1['total'] == 2 and page1['orders'][0]['order_id'] == second
    assert page2['orders'][0]['total_price'] == 500


@pytest.mark.parametrize('field,keyword', [('title','数据库'),('title','TRANSACTION'),('tags','索引优化'),
                                        ('content','并发控制'),('book_intro','recovery'),('all','事务')])
def test_search_fields(api, world, field, keyword):
    result = api('/search', {'keyword':keyword,'field':field,'store_id':world['store_id']})
    assert result['total'] == 1 and result['books'][0]['id'] == world['book_id']


def test_search_scope_and_pagination(api, world):
    result = api('/search', {'keyword':'数据库','page_size':1})
    assert result['total'] >= 1 and len(result['books']) == 1
    assert api('/search', {'keyword':'数据库','store_id':'missing'})['total'] == 0
    assert api('/search', {'keyword':'数据库','store_id':world['store_id'],'page':2})['books'] == []
    assert api('/search', {'keyword':"' OR 1=1 --"})['total'] == 0


def test_balance_withdrawal_and_account_closure(api, world, order):
    buyer, seller = world['buyer'], world['seller']
    data = {'user_id':buyer['user_id'],'password':'password'}
    api('/buyer/add_funds', {**data,'add_value':-1}, expected=519)
    api('/auth/unregister', data, expected=409)
    api('/auth/unregister', {'user_id':seller['user_id'],'password':'password'}, expected=409)
    api('/buyer/cancel_order', {'user_id':buyer['user_id'],'order_id':order}, buyer['token'])
    api('/buyer/add_funds', {**data,'add_value':10})
    api('/auth/unregister', data, expected=409)
    api('/buyer/add_funds', {**data,'add_value':-10})
    api('/auth/unregister', data)
    api('/auth/me', {'user_id':buyer['user_id']}, buyer['token'], 401)
    api('/auth/register', data, expected=512)


def test_seller_closure_hides_listings(api, world):
    seller, buyer = world['seller'], world['buyer']
    api('/auth/unregister', {'user_id':seller['user_id'],'password':'password'})
    assert api('/search', {'keyword':'数据库','store_id':world['store_id']})['total'] == 0
    api('/buyer/new_order', {'user_id':buyer['user_id'],'store_id':world['store_id'],
                            'books':[{'id':world['book_id'],'count':1}]}, buyer['token'], 409)


def test_sessions_and_password_revocation(api, world, db):
    buyer = world['buyer']
    data = {'user_id':buyer['user_id'],'password':'password','terminal':'second-device'}
    other_token = api('/auth/login', data)['token']
    api('/auth/logout', {'user_id':buyer['user_id']}, other_token)
    api('/auth/me', {'user_id':buyer['user_id']}, other_token, 401)
    api('/auth/me', {'user_id':buyer['user_id']}, buyer['token'])
    api('/auth/password', {'user_id':buyer['user_id'],'oldPassword':'password','newPassword':'new-password'})
    api('/auth/me', {'user_id':buyer['user_id']}, buyer['token'], 401)
    new_token = api('/auth/login', {**data,'password':'new-password'})['token']
    with db.pool.connection() as conn:
        conn.execute("UPDATE sessions SET expires_at=clock_timestamp()-interval '1 second' WHERE user_id=%s", (buyer['user_id'],))
    api('/auth/me', {'user_id':buyer['user_id']}, new_token, 401)
    api('/auth/login', {**data,'password':'new-password'})
    assert sql_one(db,'SELECT count(*) AS n FROM sessions WHERE user_id=%s',(buyer['user_id'],))['n'] == 1


def test_self_purchase_preserves_balance(api, world, db):
    seller = world['seller']
    api('/buyer/add_funds', {'user_id':seller['user_id'],'password':'password','add_value':1000})
    oid = api('/buyer/new_order', {'user_id':seller['user_id'],'store_id':world['store_id'],
                                  'books':[{'id':world['book_id'],'count':1}]}, seller['token'])['order_id']
    api('/buyer/payment', {'user_id':seller['user_id'],'password':'password','order_id':oid})
    assert api('/auth/me', {'user_id':seller['user_id']}, seller['token'])['balance'] == 1000
    assert sql_one(db,'SELECT count(*) AS n FROM wallet_entries WHERE order_id=%s',(oid,))['n'] == 2
