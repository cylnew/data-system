import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import uuid
import psycopg
import pytest
from fastapi.testclient import TestClient
from app.main import app

URL=os.getenv("DATABASE_URL","postgresql://douban:douban_dev_password@localhost:5432/douban")

def test_openapi_exposes_required_routes():
    response=TestClient(app).get("/")
    assert response.status_code==200 and "新豆瓣" in response.text
    schema=app.openapi()
    paths=schema["paths"]
    for path in ("/api/register","/api/login","/api/works","/api/rankings","/api/lists","/api/me/feed"):
        assert path in paths

def test_registration_review_stats_and_self_follow_constraint():
    try:
        with psycopg.connect(URL) as conn:
            work=conn.execute("SELECT id FROM works ORDER BY id LIMIT 1").fetchone()
            assert work, "seed.sql must be loaded"
            work_id=work[0]
    except Exception as e:
        pytest.skip(f"PostgreSQL unavailable or schema/seed not initialized: {e}")
    username="test_"+uuid.uuid4().hex[:16]
    client=TestClient(app)
    user_id=None
    try:
        res=client.post("/api/register",json={"username":username,"password":"CourseTest123!","nickname":"集成测试"})
        assert res.status_code==201, res.text
        user_id=res.json()["id"]
        assert client.post("/api/register",json={"username":username,"password":"CourseTest123!","nickname":"重复"}).status_code==409
        res=client.post("/api/login",json={"username":username,"password":"CourseTest123!"})
        assert res.status_code==200 and "session" in client.cookies
        res=client.put(f"/api/works/{work_id}/review",json={"rating":5,"content":"集成测试短评"})
        assert res.status_code==200, res.text
        detail=client.get(f"/api/works/{work_id}").json()
        assert detail["rating_count"]>=1 and detail["average_rating"] is not None
        res=client.put(f"/api/works/{work_id}/review",json={"rating":4,"content":"修改后的短评"})
        assert res.status_code==200
        with psycopg.connect(URL) as conn:
            rows=conn.execute("SELECT rating,content FROM reviews WHERE user_id=%s AND work_id=%s",(user_id,work_id)).fetchall()
            assert rows==[(4,"修改后的短评")]
            with pytest.raises(psycopg.errors.CheckViolation):
                conn.execute("UPDATE reviews SET rating=6 WHERE user_id=%s AND work_id=%s",(user_id,work_id))
            conn.rollback()
            with pytest.raises(psycopg.errors.UniqueViolation):
                conn.execute("INSERT INTO reviews(user_id,work_id,rating) VALUES(%s,%s,3)",(user_id,work_id))
            conn.rollback()
            with pytest.raises(psycopg.errors.CheckViolation):
                conn.execute("INSERT INTO follows(follower_id,followed_id) VALUES(%s,%s)",(user_id,user_id))
            conn.rollback()
        assert client.put(f"/api/users/{user_id}/follow").status_code==400
        assert client.delete(f"/api/works/{work_id}/review").status_code==200
    finally:
        if user_id:
            with psycopg.connect(URL) as conn:
                conn.execute("DELETE FROM users WHERE id=%s",(user_id,))
