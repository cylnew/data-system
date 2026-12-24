"""Generate clearly labelled synthetic fixtures when upstream book.db is empty."""
import argparse
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def generate(target, count=200):
    target = Path(target)
    if target.exists() and target.stat().st_size:
        raise RuntimeError('Refusing to overwrite a nonempty catalogue')
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(target) as conn:
        conn.execute('''CREATE TABLE book (id TEXT PRIMARY KEY,title TEXT,author TEXT,publisher TEXT,
            original_title TEXT,translator TEXT,pub_year TEXT,pages INTEGER,price INTEGER,
            currency_unit TEXT,binding TEXT,isbn TEXT,author_intro TEXT,book_intro TEXT,
            content TEXT,tags TEXT,picture BLOB)''')
        for i in range(count):
            topic = ['数据库原理','分布式系统','Python 编程','文学与历史'][i % 4]
            conn.execute('INSERT INTO book VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (f'{1000000+i}',f'{topic}（合成测试样本 {i:03d}）','测试作者','测试出版社',
                 '', '', '2026', 100+i, 1000+i*13, 'CNY', '平装', f'TEST-{i:06d}',
                 '本条目是自动化测试数据，不是真实出版物。',
                 f'{topic}。database transaction concurrency search 示例内容。',
                 '第一章 基础\n第二章 索引\n第三章 事务\n第四章 实验',
                 f'合成测试\n{topic}\n计算机', b'synthetic-image-fixture'))
    return count


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'fe/data/book.db')
    args = parser.parse_args()
    print(f'Generated {generate(args.output)} synthetic sample books')
