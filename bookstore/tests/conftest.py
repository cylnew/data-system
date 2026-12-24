import uuid

import pytest


@pytest.fixture
def api(client):
    def post(url, data=None, token='', expected=200):
        response = client.post(url, json=data or {}, headers={'token': token})
        assert response.status_code == expected, (url, response.status_code, response.get_json())
        return response.get_json()
    return post


@pytest.fixture
def world(api):
    suffix = uuid.uuid4().hex
    users = {}
    for role in ('seller', 'buyer', 'other'):
        uid = f'{role}_{suffix}'
        api('/auth/register', {'user_id': uid, 'password': 'password'})
        token = api('/auth/login', {'user_id': uid, 'password': 'password', 'terminal': 'tests'})['token']
        users[role] = {'user_id': uid, 'token': token}
    users['store_id'] = 'store_' + suffix
    seller = users['seller']
    api('/seller/create_store', {'user_id': seller['user_id'], 'store_id': users['store_id']}, seller['token'])
    users['book_id'] = 'book_' + suffix
    users['info'] = {'id': users['book_id'], 'title': '数据库事务 Transaction Handbook', 'price': 250,
                     'tags': ['索引优化', '数据库'], 'content': '目录 第一章 并发控制 第二章 锁',
                     'book_intro': '关系数据库 concurrency recovery guide', 'pages': 200,
                     'pictures': ['aW1hZ2U=']}
    api('/seller/add_book', {'user_id': seller['user_id'], 'store_id': users['store_id'],
                            'book_info': users['info'], 'stock_level': 10}, seller['token'])
    return users


@pytest.fixture
def order(api, world):
    buyer = world['buyer']
    return api('/buyer/new_order', {'user_id': buyer['user_id'], 'store_id': world['store_id'],
                'books': [{'id': world['book_id'], 'count': 2}]}, buyer['token'])['order_id']
