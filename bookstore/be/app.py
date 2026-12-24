import os

from flask import Flask, jsonify, request
from psycopg import DataError, IntegrityError, OperationalError
from psycopg_pool import PoolTimeout
from werkzeug.exceptions import HTTPException

from .db import Database
from .service import Bookstore
from .validation import APIError


def create_app(db=None, order_ttl=None):
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
    database = db or Database()
    database.initialize()
    service = Bookstore(database, order_ttl=order_ttl if order_ttl is not None
                        else int(os.getenv('ORDER_TTL_SECONDS', '1800')))
    app.extensions['database'] = database
    app.extensions['bookstore'] = service

    def endpoint(method):
        def handle():
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                raise APIError(400, 'Request body must be a JSON object')
            result = method(data, request.headers.get('token', ''))
            status = 200
            if isinstance(result, tuple):
                result, status = result
            return jsonify({'message': 'ok', **result}), status
        return handle

    routes = {
        '/auth/register': service.register, '/auth/login': service.login,
        '/auth/logout': service.logout, '/auth/password': service.password,
        '/auth/unregister': service.unregister, '/auth/me': service.account,
        '/seller/create_store': service.create_store, '/seller/add_book': service.add_book,
        '/seller/add_stock_level': service.add_stock_level, '/seller/ship': service.ship,
        '/seller/orders': service.seller_orders,
        '/buyer/add_funds': service.add_funds, '/buyer/new_order': service.new_order,
        '/buyer/payment': service.payment, '/buyer/receive': service.receive,
        '/buyer/cancel_order': service.cancel, '/buyer/orders': service.list_orders,
        '/search': service.search,
    }
    for url, method in routes.items():
        app.add_url_rule(url, endpoint=url, view_func=endpoint(method), methods=['POST'])

    @app.get('/health')
    def health():
        with database.pool.connection() as conn:
            conn.execute('SELECT 1')
        return jsonify(message='ok', database='postgresql')

    @app.errorhandler(APIError)
    def domain_error(error):
        return jsonify(message=error.message), error.status

    @app.errorhandler(DataError)
    @app.errorhandler(IntegrityError)
    def invalid_data(error):
        app.logger.warning('Database rejected request: %s', type(error).__name__)
        return jsonify(message='Request violates a database constraint'), 400

    @app.errorhandler(OperationalError)
    @app.errorhandler(PoolTimeout)
    def unavailable(error):
        app.logger.error('Database unavailable: %s', type(error).__name__)
        return jsonify(message='Database temporarily unavailable; retry request'), 503

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(message=error.description), error.code

    return app
