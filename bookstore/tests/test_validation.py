import pytest


@pytest.mark.parametrize('payload', [None, [], 'text', 1, True])
def test_json_object_required(client, payload):
    response = client.post('/auth/register', json=payload)
    assert response.status_code == 400 and 'message' in response.get_json()


def test_health_and_http_errors(client):
    assert client.get('/health').get_json()['database'] == 'postgresql'
    assert client.get('/missing').status_code == 404
    assert client.get('/auth/register').status_code == 405
    assert client.post('/auth/register',data='{}',content_type='text/plain').status_code == 400
    response = client.post('/auth/register',data=b'x'*(16*1024*1024+1),content_type='application/json')
    assert response.status_code == 413


@pytest.mark.parametrize('user_id,password', [('', 'pw'),('a',''),([], 'pw'),('a',123),('x'*257,'pw'),('a\x00b','pw')])
def test_invalid_registration(api,user_id,password):
    api('/auth/register', {'user_id':user_id,'password':password},expected=400)


@pytest.mark.parametrize('payload', [
    {'keyword':'x','field':'title); DROP TABLE users;--'}, {'keyword':''}, {'keyword':'!!!'},
    {'keyword':'数据库','page':0}, {'keyword':'数据库','page_size':101},
    {'keyword':'数据库','page':True}, {'keyword':'数据库','page_size':'20'},
    {'keyword':'数据库','store_id':[]},
])
def test_invalid_search(api,payload):
    api('/search',payload,expected=400)


@pytest.mark.parametrize('books', [[],None,[1],[{'id':'x','count':0}],
    [{'id':'x','count':-1}],[{'id':'x','count':True}],[{'id':'x','count':1.2}],
    [{'id':'x','count':1_000_001}], [{'id':'x','count':600000}]*2])
def test_invalid_orders(api,books):
    api('/buyer/new_order', {'user_id':'u','store_id':'s','books':books},expected=400)


@pytest.mark.parametrize('change', [
    {'title':''},{'price':-1},{'price':True},{'pages':-1},{'content':['not text']},
    {'tags':'bad'},{'tags':['']},{'pictures':'bad'},{'pictures':['not@base64']},
    {'pictures':['']},{'pictures':['aQ==']*21},
])
def test_invalid_book_info(api,change):
    info = {'id':'test','title':'title','price':1,**change}
    api('/seller/add_book', {'user_id':'u','store_id':'s','stock_level':1,'book_info':info},expected=400)


def test_book_missing_object(api):
    api('/seller/add_book', {'book_info':[]},expected=400)


def test_store_authorization_and_missing_resources(api,world):
    seller,buyer = world['seller'],world['buyer']
    data = {'user_id':buyer['user_id'],'store_id':world['store_id'],'book_info':world['info'],'stock_level':1}
    api('/seller/add_book',data,buyer['token'],403)
    api('/seller/create_store',{'user_id':seller['user_id'],'store_id':'x'},expected=401)
    api('/buyer/new_order',{'user_id':buyer['user_id'],'store_id':'missing',
                           'books':[{'id':'x','count':1}]},buyer['token'],513)
    api('/buyer/payment',{'user_id':buyer['user_id'],'password':'password','order_id':'missing'},expected=518)
    api('/buyer/orders',{'user_id':buyer['user_id'],'status':'invalid'},buyer['token'],400)
    api('/seller/add_stock_level',{'user_id':seller['user_id'],'store_id':world['store_id'],
                                  'book_id':world['book_id'],'add_stock_level':-1},seller['token'],400)


def test_database_constraints_and_recovery(api,world,db):
    seller = world['seller']
    with db.pool.connection() as conn:
        conn.execute('UPDATE inventory SET stock_level=2147483647 WHERE store_id=%s',(world['store_id'],))
    api('/seller/add_stock_level',{'user_id':seller['user_id'],'store_id':world['store_id'],
                                  'book_id':world['book_id'],'add_stock_level':1},seller['token'],400)
    api('/auth/me',{'user_id':seller['user_id']},seller['token'])
    with db.pool.connection() as conn:
        assert conn.execute('SELECT stock_level FROM inventory WHERE store_id=%s',
                            (world['store_id'],)).fetchone()['stock_level'] == 2147483647


def test_password_and_token_are_not_stored_plaintext(world,db):
    buyer=world['buyer']
    with db.pool.connection() as conn:
        row = conn.execute('SELECT password_hash,token_hash FROM users JOIN sessions USING(user_id) WHERE user_id=%s',
                           (buyer['user_id'],)).fetchone()
    assert row['password_hash'] != 'password'
    assert row['token_hash'] != buyer['token'] and len(row['token_hash']) == 64
