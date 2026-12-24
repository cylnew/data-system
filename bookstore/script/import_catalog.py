"""Import a SQLite source catalogue through the same validated service operations."""
import argparse
import base64
import getpass
import os
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from be.db import Database
from be.service import Bookstore
from be.validation import APIError


def import_catalog(service, source, user_id, password, store_id, stock=100):
    try:
        service.register({'user_id':user_id,'password':password})
    except APIError as error:
        if error.status != 512:
            raise
    token = service.login({'user_id':user_id,'password':password,'terminal':'catalog-import'})['token']
    try:
        service.create_store({'user_id':user_id,'store_id':store_id},token)
    except APIError as error:
        if error.status != 514:
            raise
    imported = skipped = 0
    try:
        conn = sqlite3.connect(Path(source).resolve().as_uri() + '?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        try:
            for row in conn.execute('SELECT * FROM book ORDER BY id'):
                info = dict(row)
                info['tags'] = [tag.strip() for tag in (info.get('tags') or '').split('\n') if tag.strip()]
                image = info.pop('picture', None)
                info['pictures'] = [base64.b64encode(image).decode()] if image else []
                try:
                    service.add_book({'user_id':user_id,'store_id':store_id,'book_info':info,'stock_level':stock},token)
                    imported += 1
                except APIError as error:
                    if error.status != 516:
                        raise
                    skipped += 1
        finally:
            conn.close()
    finally:
        service.logout({'user_id':user_id},token)
    return {'imported':imported,'already_listed':skipped}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[1]/'fe/data/book.db')
    parser.add_argument('--seller',default='demo_seller')
    parser.add_argument('--store',default='demo_store')
    parser.add_argument('--password-env',default='BOOKSTORE_SEED_PASSWORD')
    args = parser.parse_args()
    password = os.getenv(args.password_env) or getpass.getpass('Seller password: ')
    db = Database()
    try:
        db.initialize()
        print(import_catalog(Bookstore(db),args.source,args.seller,password,args.store))
    finally:
        db.close()


if __name__ == '__main__':
    main()
