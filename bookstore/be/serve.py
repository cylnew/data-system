"""Run the assignment server, including the periodic expiration worker."""
import argparse

from .app import create_app
from .worker import ExpiryWorker


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=5000)
    args = parser.parse_args()
    app = create_app()
    worker = ExpiryWorker(app.extensions['bookstore'])
    worker.start()
    try:
        app.run(host=args.host, port=args.port, threaded=True, use_reloader=False)
    finally:
        worker.stop()
        app.extensions['database'].close()


if __name__ == '__main__':
    main()
