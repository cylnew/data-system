import argparse
import logging
import threading

from .db import Database
from .service import Bookstore


class ExpiryWorker:
    def __init__(self, service, interval=5):
        self.service = service
        self.interval = interval
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name='order-expiry', daemon=True)

    def run(self):
        while not self.stop_event.is_set():
            try:
                self.service.expire_due()
            except Exception:
                logging.exception('Expiration pass failed; next pass will retry')
            self.stop_event.wait(self.interval)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=20)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    db = Database()
    db.initialize()
    service = Bookstore(db)
    try:
        if args.once:
            print(f'Cancelled {service.expire_due()} overdue orders')
        else:
            ExpiryWorker(service).run()
    except KeyboardInterrupt:
        pass
    finally:
        db.close()


if __name__ == '__main__':
    main()
