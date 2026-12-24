"""Bookstore use cases. Every operation owns one database transaction."""
import base64
import binascii
import hashlib
import secrets
import uuid
from collections import Counter

from psycopg import sql
from werkzeug.security import check_password_hash, generate_password_hash

from .validation import APIError, integer, text, tokens


class Bookstore:
    def __init__(self, db, order_ttl=1800, session_ttl=3600):
        self.db = db
        self.order_ttl = order_ttl
        self.session_ttl = session_ttl

    @staticmethod
    def digest(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def password_user(self, conn, user_id, password, lock=False):
        text(user_id, 'user_id')
        text(password, 'password', 1024)
        user = conn.execute('SELECT * FROM users WHERE user_id=%s AND active' +
                            (' FOR UPDATE' if lock else ''), (user_id,)).fetchone()
        if not user or not check_password_hash(user['password_hash'], password):
            raise APIError(401, 'Invalid user or password')
        return user

    def token_user(self, conn, data, token):
        uid = text(data.get('user_id'), 'user_id')
        if not isinstance(token, str) or not token:
            raise APIError(401, 'Missing token')
        row = conn.execute('''SELECT u.user_id FROM users u JOIN sessions s USING(user_id)
                              WHERE u.user_id=%s AND u.active AND s.token_hash=%s
                              AND s.expires_at>clock_timestamp()''',
                           (uid, self.digest(token))).fetchone()
        if not row:
            raise APIError(401, 'Invalid or expired token')
        return uid

    def owner(self, conn, store_id, user_id):
        row = conn.execute('SELECT * FROM stores WHERE store_id=%s',
                           (text(store_id, 'store_id'),)).fetchone()
        if not row:
            raise APIError(513, 'Store not found')
        if row['owner_id'] != user_id:
            raise APIError(403, 'Store belongs to another seller')
        return row

    def register(self, data, token=''):
        uid = text(data.get('user_id'), 'user_id')
        password = text(data.get('password'), 'password', 1024)
        with self.db.pool.connection() as conn:
            inserted = conn.execute('''INSERT INTO users(user_id,password_hash) VALUES(%s,%s)
                ON CONFLICT DO NOTHING RETURNING user_id''',
                                    (uid, generate_password_hash(password))).fetchone()
            if not inserted:
                raise APIError(512, 'User already exists (including closed accounts)')
        return {}

    def login(self, data, token=''):
        terminal = text(data.get('terminal'), 'terminal')
        with self.db.pool.connection() as conn:
            user = self.password_user(conn, data.get('user_id'), data.get('password'), lock=True)
            value = secrets.token_urlsafe(32)
            conn.execute('DELETE FROM sessions WHERE user_id=%s AND expires_at<=clock_timestamp()',
                         (user['user_id'],))
            conn.execute('''INSERT INTO sessions VALUES(%s,%s,%s,
                          clock_timestamp() + %s * interval '1 second')''',
                         (self.digest(value), user['user_id'], terminal, self.session_ttl))
        return {'token': value}

    def logout(self, data, token=''):
        with self.db.pool.connection() as conn:
            self.token_user(conn, data, token)
            conn.execute('DELETE FROM sessions WHERE token_hash=%s', (self.digest(token),))
        return {}

    def password(self, data, token=''):
        new = text(data.get('newPassword'), 'newPassword', 1024)
        with self.db.pool.connection() as conn:
            user = self.password_user(conn, data.get('user_id'), data.get('oldPassword'), lock=True)
            conn.execute('UPDATE users SET password_hash=%s WHERE user_id=%s',
                         (generate_password_hash(new), user['user_id']))
            conn.execute('DELETE FROM sessions WHERE user_id=%s', (user['user_id'],))
        return {}

    def unregister(self, data, token=''):
        with self.db.pool.connection() as conn:
            user = self.password_user(conn, data.get('user_id'), data.get('password'), lock=True)
            active = conn.execute('''SELECT 1 FROM orders o JOIN stores s USING(store_id)
                WHERE (o.buyer_id=%s OR s.owner_id=%s) AND o.status IN ('pending','paid','shipped')
                LIMIT 1''', (user['user_id'], user['user_id'])).fetchone()
            if active or user['balance']:
                raise APIError(409, 'Settle open orders and withdraw balance before closing account')
            conn.execute('UPDATE users SET active=FALSE WHERE user_id=%s', (user['user_id'],))
            conn.execute('DELETE FROM sessions WHERE user_id=%s', (user['user_id'],))
        return {}

    def create_store(self, data, token=''):
        with self.db.pool.connection() as conn:
            uid = self.token_user(conn, data, token)
            row = conn.execute('''INSERT INTO stores VALUES(%s,%s) ON CONFLICT DO NOTHING
                                  RETURNING store_id''', (text(data.get('store_id'), 'store_id'), uid)).fetchone()
            if not row:
                raise APIError(514, 'Store already exists')
        return {}

    def add_book(self, data, token=''):
        info = data.get('book_info')
        if not isinstance(info, dict):
            raise APIError(400, 'book_info must be an object')
        bid = text(info.get('id'), 'book id')
        title = text(info.get('title'), 'title', 2000)
        # The supplied SQLite catalogue contains nullable prices. Treat these as free samples.
        price = integer(info.get('price') if info.get('price') is not None else 0, 'price')
        stock = integer(data.get('stock_level'), 'stock_level')
        fields = ['author','publisher','original_title','translator','pub_year','binding',
                  'isbn','author_intro','book_intro','content']
        values = []
        for field in fields:
            value = info.get(field) or ''
            if not isinstance(value, str) or '\x00' in value or len(value) > 1_000_000:
                raise APIError(400, f'Invalid {field}')
            values.append(value)
        pages = info.get('pages')
        if pages is not None:
            integer(pages, 'pages')
        tags = info.get('tags', [])
        pictures = info.get('pictures', [])
        if not isinstance(tags, list) or len(tags) > 200:
            raise APIError(400, 'Invalid tags')
        tags = sorted({text(tag, 'tag', 256) for tag in tags})
        if not isinstance(pictures, list) or len(pictures) > 20:
            raise APIError(400, 'Invalid pictures')
        try:
            images = [base64.b64decode(text(p, 'picture', 5_000_000), validate=True) for p in pictures]
        except (ValueError, binascii.Error):
            raise APIError(400, 'Invalid base64 picture') from None
        vectors = [tokens(title), tokens(' '.join(tags)), tokens(values[-1]), tokens(values[-2])]
        with self.db.pool.connection() as conn:
            uid = self.token_user(conn, data, token)
            self.owner(conn, data.get('store_id'), uid)
            inserted = conn.execute('''INSERT INTO books
                (book_id,title,author,publisher,original_title,translator,pub_year,binding,isbn,
                 author_intro,book_intro,content,pages,search_title,search_tags,search_content,search_intro,search_all)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                        to_tsvector('simple',%s),to_tsvector('simple',%s),to_tsvector('simple',%s),
                        to_tsvector('simple',%s),to_tsvector('simple',%s))
                ON CONFLICT DO NOTHING RETURNING book_id''',
                (bid, title, *values, pages, *vectors, ' '.join(vectors))).fetchone()
            if inserted:
                for tag in tags:
                    conn.execute('INSERT INTO book_tags VALUES(%s,%s)', (bid, tag))
                for index, image in enumerate(images):
                    conn.execute('INSERT INTO book_pictures VALUES(%s,%s,%s)', (bid, index, image))
            listing = conn.execute('''INSERT INTO inventory VALUES(%s,%s,%s,%s)
                ON CONFLICT DO NOTHING RETURNING book_id''',
                (data['store_id'], bid, price, stock)).fetchone()
            if not listing:
                raise APIError(516, 'Book already listed in this store')
        return {}

    def add_stock_level(self, data, token=''):
        amount = integer(data.get('add_stock_level'), 'add_stock_level')
        with self.db.pool.connection() as conn:
            uid = self.token_user(conn, data, token)
            self.owner(conn, data.get('store_id'), uid)
            row = conn.execute('''UPDATE inventory SET stock_level=stock_level+%s
                WHERE store_id=%s AND book_id=%s RETURNING stock_level''',
                (amount, data['store_id'], text(data.get('book_id'), 'book_id'))).fetchone()
            if not row:
                raise APIError(515, 'Book not found')
        return row

    def add_funds(self, data, token=''):
        amount = integer(data.get('add_value'), 'add_value', -2_147_483_647)
        with self.db.pool.connection() as conn:
            user = self.password_user(conn, data.get('user_id'), data.get('password'), lock=True)
            if user['balance'] + amount < 0:
                raise APIError(519, 'Insufficient funds for withdrawal')
            conn.execute('UPDATE users SET balance=balance+%s WHERE user_id=%s', (amount, user['user_id']))
            conn.execute("INSERT INTO wallet_entries(user_id,amount,kind) VALUES(%s,%s,'adjustment')",
                         (user['user_id'], amount))
        return {'balance': user['balance'] + amount}

    def new_order(self, data, token=''):
        books = data.get('books')
        if not isinstance(books, list) or not 1 <= len(books) <= 100:
            raise APIError(400, 'books must contain 1 to 100 items')
        counts = Counter()
        for book in books:
            if not isinstance(book, dict):
                raise APIError(400, 'Invalid order item')
            bid = text(book.get('id'), 'book id')
            counts[bid] += integer(book.get('count'), 'count', 1, 1_000_000)
            integer(counts[bid], 'total quantity', 1, 1_000_000)
        sid = text(data.get('store_id'), 'store_id')
        with self.db.pool.connection() as conn:
            uid = self.token_user(conn, data, token)
            store = conn.execute('SELECT * FROM stores WHERE store_id=%s', (sid,)).fetchone()
            if not store:
                raise APIError(513, 'Store not found')
            # Account closure cannot race with an order; same global lock order as payment.
            users = conn.execute('''SELECT user_id,active FROM users WHERE user_id=ANY(%s)
                                    ORDER BY user_id FOR SHARE''', ([uid, store['owner_id']],)).fetchall()
            if any(not user['active'] for user in users):
                raise APIError(409, 'Account is closed')
            items = []
            for bid, count in sorted(counts.items()):
                row = conn.execute('''SELECT i.*, b.title FROM inventory i JOIN books b USING(book_id)
                    WHERE store_id=%s AND book_id=%s FOR UPDATE OF i''', (sid, bid)).fetchone()
                if not row:
                    raise APIError(515, 'Book not found in store')
                if row['stock_level'] < count:
                    raise APIError(517, 'Insufficient stock')
                conn.execute('UPDATE inventory SET stock_level=stock_level-%s WHERE store_id=%s AND book_id=%s',
                             (count, sid, bid))
                items.append((bid, count, row['price'], row['title']))
            total = sum(count * price for _, count, price, _ in items)
            oid = str(uuid.uuid4())
            conn.execute('''INSERT INTO orders(order_id,buyer_id,store_id,total_price,expires_at)
                            VALUES(%s,%s,%s,%s,clock_timestamp()+%s * interval '1 second')''',
                         (oid, uid, sid, total, self.order_ttl))
            for bid, count, price, title in items:
                conn.execute('INSERT INTO order_items VALUES(%s,%s,%s,%s,%s)', (oid, bid, count, price, title))
        return {'order_id': oid, 'total_price': total}

    @staticmethod
    def locked_order(conn, oid):
        order = conn.execute('''SELECT o.*,s.owner_id
            FROM orders o JOIN stores s USING(store_id) WHERE order_id=%s FOR UPDATE OF o''',
                             (text(oid, 'order_id'),)).fetchone()
        if not order:
            raise APIError(518, 'Order not found')
        # Read time after lock acquisition; SELECT expressions can be evaluated before waiting.
        order['expired'] = conn.execute('SELECT %s<=clock_timestamp() AS expired',
                                        (order['expires_at'],)).fetchone()['expired']
        return order

    @staticmethod
    def cancel_locked(conn, order, reason):
        # Caller owns the order lock and has verified pending. Stock is restored exactly once.
        items = conn.execute('SELECT * FROM order_items WHERE order_id=%s ORDER BY book_id',
                             (order['order_id'],)).fetchall()
        for item in items:
            conn.execute('UPDATE inventory SET stock_level=stock_level+%s WHERE store_id=%s AND book_id=%s',
                         (item['quantity'], order['store_id'], item['book_id']))
        conn.execute("""UPDATE orders SET status='cancelled',cancelled_at=clock_timestamp(),cancel_reason=%s
                        WHERE order_id=%s""", (reason, order['order_id']))

    def payment(self, data, token=''):
        with self.db.pool.connection() as conn:
            user = self.password_user(conn, data.get('user_id'), data.get('password'))
            order = self.locked_order(conn, data.get('order_id'))
            if order['buyer_id'] != user['user_id']:
                raise APIError(403, 'Order belongs to another buyer')
            if order['status'] != 'pending':
                raise APIError(409, 'Only pending orders can be paid')
            if order['expired']:
                self.cancel_locked(conn, order, 'timeout')
                # Return an error after COMMIT, so expiration is not accidentally rolled back.
                return {'message': 'Order expired and was cancelled'}, 409
            rows = conn.execute('''SELECT * FROM users WHERE user_id=ANY(%s)
                ORDER BY user_id FOR UPDATE''', ([user['user_id'], order['owner_id']],)).fetchall()
            balances = {row['user_id']: row for row in rows}
            # Recheck credentials after locking: concurrent password changes revoke old credentials.
            self.password_user(conn, user['user_id'], data['password'])
            if conn.execute('SELECT %s<=clock_timestamp() AS expired',
                            (order['expires_at'],)).fetchone()['expired']:
                self.cancel_locked(conn, order, 'timeout')
                return {'message': 'Order expired and was cancelled'}, 409
            if not balances[order['owner_id']]['active']:
                raise APIError(409, 'Seller account is closed')
            total = order['total_price']
            if balances[user['user_id']]['balance'] < total:
                raise APIError(519, 'Insufficient funds')
            for uid, delta, kind in [(user['user_id'], -total, 'payment'), (order['owner_id'], total, 'sale')]:
                conn.execute('UPDATE users SET balance=balance+%s WHERE user_id=%s', (delta, uid))
                conn.execute('INSERT INTO wallet_entries(user_id,order_id,amount,kind) VALUES(%s,%s,%s,%s)',
                             (uid, order['order_id'], delta, kind))
            conn.execute("UPDATE orders SET status='paid',paid_at=clock_timestamp() WHERE order_id=%s",
                         (order['order_id'],))
        return {}

    def transition(self, data, token, action):
        with self.db.pool.connection() as conn:
            uid = self.token_user(conn, data, token)
            order = self.locked_order(conn, data.get('order_id'))
            actor = order['owner_id'] if action == 'ship' else order['buyer_id']
            if uid != actor:
                raise APIError(403, 'Not authorized for this order')
            expected = {'ship': 'paid', 'receive': 'shipped', 'cancel': 'pending'}[action]
            if order['status'] != expected:
                raise APIError(409, f'Order must be {expected}')
            if action == 'cancel':
                self.cancel_locked(conn, order, 'timeout' if order['expired'] else 'buyer')
            else:
                status, timestamp = {'ship': ('shipped', 'shipped_at'), 'receive': ('received', 'received_at')}[action]
                conn.execute(sql.SQL('UPDATE orders SET status=%s,{}=clock_timestamp() WHERE order_id=%s')
                             .format(sql.Identifier(timestamp)), (status, order['order_id']))
        return {}

    def ship(self, data, token=''):
        return self.transition(data, token, 'ship')

    def receive(self, data, token=''):
        return self.transition(data, token, 'receive')

    def cancel(self, data, token=''):
        return self.transition(data, token, 'cancel')

    def expire_due(self, limit=100):
        count = 0
        # Commit each order separately: multiple sweepers never retain inventory locks across orders.
        for _ in range(limit):
            with self.db.pool.connection() as conn:
                order = conn.execute('''SELECT * FROM orders
                    WHERE status='pending' AND expires_at<=clock_timestamp()
                    ORDER BY expires_at,order_id LIMIT 1 FOR UPDATE SKIP LOCKED''').fetchone()
                if not order:
                    break
                self.cancel_locked(conn, order, 'timeout')
                count += 1
        return count

    @staticmethod
    def pagination(data):
        page = integer(data.get('page', 1), 'page', 1, 1_000_000)
        size = integer(data.get('page_size', 20), 'page_size', 1, 100)
        return page, size

    def list_orders(self, data, token='', seller=False):
        page, size = self.pagination(data)
        status = data.get('status')
        if status is not None and status not in ('pending','paid','shipped','received','cancelled'):
            raise APIError(400, 'Invalid order status')
        with self.db.pool.connection() as conn:
            uid = self.token_user(conn, data, token)
            # Opportunistic bounded sweep; the background worker also runs without requests.
        self.expire_due()
        with self.db.pool.connection() as conn:
            where = 's.owner_id=%s' if seller else 'o.buyer_id=%s'
            params = [uid]
            if status:
                where += ' AND o.status=%s'
                params.append(status)
            if data.get('order_id'):
                where += ' AND o.order_id=%s'
                params.append(text(data['order_id'], 'order_id'))
            # Repeatable read gives the count and page a consistent snapshot.
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            total = conn.execute('SELECT count(*) AS n FROM orders o JOIN stores s USING(store_id) WHERE ' + where,
                                 params).fetchone()['n']
            rows = conn.execute('SELECT o.* FROM orders o JOIN stores s USING(store_id) WHERE ' + where +
                ' ORDER BY o.created_at DESC,o.order_id LIMIT %s OFFSET %s',
                [*params, size, (page - 1) * size]).fetchall()
            for row in rows:
                row['items'] = conn.execute('SELECT book_id,quantity,unit_price,title FROM order_items '
                                           'WHERE order_id=%s ORDER BY book_id', (row['order_id'],)).fetchall()
        return {'orders': rows, 'total': total, 'page': page, 'page_size': size}

    def seller_orders(self, data, token=''):
        return self.list_orders(data, token, seller=True)

    def search(self, data, token=''):
        page, size = self.pagination(data)
        keyword = text(data.get('keyword'), 'keyword', 200)
        field = data.get('field', 'all')
        columns = {'all':'search_all','title':'search_title','tags':'search_tags',
                   'content':'search_content','book_intro':'search_intro'}
        if field not in columns:
            raise APIError(400, 'Invalid search field')
        query = tokens(keyword, query=True)
        if not query:
            raise APIError(400, 'Keyword must contain letters, digits or Chinese characters')
        where = sql.SQL('b.{} @@ plainto_tsquery(\'simple\',%s) AND u.active').format(sql.Identifier(columns[field]))
        params = [query]
        if data.get('store_id') is not None:
            where += sql.SQL(' AND i.store_id=%s')
            params.append(text(data['store_id'], 'store_id'))
        base = sql.SQL(' FROM books b JOIN inventory i USING(book_id) JOIN stores s USING(store_id) '
                       'JOIN users u ON u.user_id=s.owner_id WHERE ') + where
        with self.db.pool.connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            total = conn.execute(sql.SQL('SELECT count(*) AS n') + base, params).fetchone()['n']
            rows = conn.execute(sql.SQL('SELECT b.book_id AS id,b.title,b.author,b.publisher,i.store_id,i.price,i.stock_level')
                + base + sql.SQL(' ORDER BY b.book_id,i.store_id LIMIT %s OFFSET %s'),
                [*params, size, (page - 1) * size]).fetchall()
        return {'books': rows, 'total': total, 'page': page, 'page_size': size}

    def account(self, data, token=''):
        with self.db.pool.connection() as conn:
            uid = self.token_user(conn, data, token)
            row = conn.execute('SELECT user_id,balance,created_at FROM users WHERE user_id=%s', (uid,)).fetchone()
        return row
