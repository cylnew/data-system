"""Exercise the delivered SQL in an isolated schema, rolled back on exit."""
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest

from app.main import DATABASE_URL

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def course_db():
    schema = sql.Identifier("course_" + uuid4().hex)
    with psycopg.connect(DATABASE_URL) as conn:
        try:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
            conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(schema))
            conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
            for _ in range(2):
                conn.execute((ROOT / "seed.sql").read_text(encoding="utf-8"))
            yield conn
        finally:
            conn.rollback()


def test_clean_install_and_repeat(course_db):
    rows = course_db.execute("""
        SELECT w.title, w.source_rating, count(c.content)
        FROM works w LEFT JOIN source_comments c ON c.work_id=w.id
        WHERE w.release_date IS NOT NULL AND w.creators<>'' AND w.summary<>''
        AND EXISTS (SELECT 1 FROM work_tags t WHERE t.work_id=w.id)
        GROUP BY w.id""").fetchall()
    assert len(rows) == 8
    assert all(title and score and count == 3 for title, score, count in rows)


def test_stats_and_unique_edges(course_db):
    db = course_db
    a, b = [r[0] for r in db.execute("SELECT id FROM users ORDER BY id LIMIT 2")]
    work = db.execute("INSERT INTO works(title,category) VALUES('统计样例','movie') RETURNING id").fetchone()[0]

    def stats():
        return db.execute("""SELECT average_rating,rating_count,stars_1,stars_2,stars_3,stars_4,stars_5
                             FROM work_rating_stats WHERE work_id=%s""", (work,)).fetchone()

    assert stats() == (None, 0, 0, 0, 0, 0, 0)
    review = db.execute("INSERT INTO reviews(user_id,work_id,rating) VALUES(%s,%s,5) RETURNING id", (a,work)).fetchone()[0]
    db.execute("INSERT INTO reviews(user_id,work_id,content) VALUES(%s,%s,'仅文字')", (b,work))
    assert stats() == (5, 1, 0, 0, 0, 0, 1)
    db.execute("UPDATE reviews SET rating=2 WHERE user_id=%s AND work_id=%s", (b,work))
    assert stats() == (3.5, 2, 0, 1, 0, 0, 1)
    for query, target in [
        ("INSERT INTO review_likes(user_id,review_id) VALUES(%s,%s)", review),
        ("INSERT INTO follows(follower_id,followed_id) VALUES(%s,%s)", a),
    ]:
        db.execute(query, (b,target))
        with pytest.raises(psycopg.errors.UniqueViolation), db.transaction():
            db.execute(query, (b,target))
    db.execute("DELETE FROM reviews WHERE id=%s", (review,))
    assert stats() == (2, 1, 0, 1, 0, 0, 0)
    assert not db.execute("SELECT 1 FROM review_likes WHERE review_id=%s", (review,)).fetchone()
    db.execute("DELETE FROM reviews WHERE work_id=%s", (work,))
    assert stats() == (None, 0, 0, 0, 0, 0, 0)
