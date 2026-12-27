import os
import sys
import uuid
from pathlib import Path
import psycopg
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app

DB = os.getenv('DATABASE_URL', 'postgresql://douban:douban_dev_password@localhost:5432/douban')

def test_catalog_lists_and_social_workflows():
    with psycopg.connect(DB) as conn:
        work = conn.execute('SELECT id, title FROM works ORDER BY id LIMIT 1').fetchone()
    assert work, 'Load seed.sql before running integration tests'
    work_id, title = work
    ids = []
    try:
        with TestClient(app) as a, TestClient(app) as b:
            for client in (a, b):
                username = 'test_' + uuid.uuid4().hex[:16]
                data = {'username': username, 'password': 'CourseTest123!', 'nickname': username}
                response = client.post('/api/register', json=data)
                assert response.status_code == 201, response.text
                ids.append(response.json()['id'])
                login=client.post('/api/login', json=data)
                assert login.status_code==200 and 'HttpOnly' in login.headers['set-cookie']
            assert a.get('/api/health').json()=={'status':'ok','database':'PostgreSQL'}
            assert a.post('/api/login',json={**data,'password':'incorrect'}).status_code==401
            assert any('动画' in x['tags'] for x in a.get('/api/works',params={'q':'千与千寻','tag':'动画'}).json())
            url=f'/api/works/{work_id}'
            for status in ('想看','在看','看过'):
                assert a.put(url+'/status',json={'status':status}).json()['status']==status
            assert a.get('/api/me/records').json()['statuses'][0]['status']=='看过'
            assert a.put(url+'/review',json={'rating':0}).status_code==422
            before=a.get(url).json()
            result = a.get('/api/works', params={'q': title})
            assert result.status_code == 200 and any(w['id'] == work_id for w in result.json())
            assert a.put(f'/api/works/{work_id}/review', json={'rating': 6}).status_code == 422
            review = b.put(f'/api/works/{work_id}/review', json={'rating': 5, 'content': 'test review'})
            assert review.status_code == 200, review.text
            after=a.get(url).json()
            assert after['stars_5']==before['stars_5']+1
            assert after['rating_count']==before['rating_count']+1
            assert any(w['id']==work_id and w['average_rating']==after['average_rating'] for w in a.get('/api/rankings?limit=100').json())
            review_id = review.json()['id']
            assert a.put(f'/api/reviews/{review_id}/like').json()['liked'] is True
            def likes():
                return next(x['like_count'] for x in a.get(url).json()['reviews'] if x['id']==review_id)
            assert likes()==1
            assert a.put(f'/api/reviews/{review_id}/like').json()['liked'] is False
            assert likes()==0
            assert a.put(f'/api/users/{ids[1]}/follow').json()['following'] is True
            assert a.get(f'/api/users/{ids[1]}/social').json()['followers'][0]['id']==ids[0]
            assert any(x['id'] == review_id for x in a.get('/api/me/feed').json())
            assert a.put(f'/api/users/{ids[1]}/follow').json()['following'] is False
            result = a.post('/api/lists', json={'name': 'test list', 'is_public': False})
            assert result.status_code == 201, result.text
            list_id = result.json()['id']
            assert a.get(f'/api/lists/{list_id}').status_code==200
            assert b.get(f'/api/lists/{list_id}').status_code == 404
            assert a.post(f'/api/lists/{list_id}/items', json={'work_id': work_id,'recommendation':'推荐'}).status_code == 200
            assert a.get(f'/api/lists/{list_id}').json()['items'][0]['recommendation']=='推荐'
            assert a.post(f'/api/lists/{list_id}/items', json={'work_id': work_id}).status_code == 409
            assert a.delete(f'/api/lists/{list_id}/items/{work_id}').status_code == 200
            assert a.delete(f'/api/lists/{list_id}').status_code == 200
            assert b.delete(url+'/review').status_code==200
            assert a.get(url).json()['rating_count']==before['rating_count']
            assert a.post('/api/logout').status_code==200
            assert a.get('/api/me').status_code==401
    finally:
        with psycopg.connect(DB) as conn:
            for user_id in ids:
                conn.execute('DELETE FROM users WHERE id=%s', (user_id,))


def test_subject_import():
    from scripts.scrape_douban import parse_subject
    from scripts.import_scraped import import_rows
    html="""<h1><span>测试条目</span></h1><div id="info"><a rel="v:directedBy">测试导演</a>2000-01-02(中国)</div>
    <strong property="v:average">8.5</strong><span property="v:genre">动画</span>
    <div class="comment-item"><span class="short">测试短评</span></div>"""
    row=parse_subject(html,'https://movie.douban.com/subject/99999999999999/')
    assert row['creators']=='测试导演' and row['release_date']=='2000-01-02'
    with psycopg.connect(DB) as conn:
        for _ in range(2):
            import_rows(conn,[row])
        assert conn.execute("""SELECT source_rating,content,name FROM works w JOIN source_comments c ON w.id=c.work_id
            JOIN work_tags wt ON w.id=wt.work_id JOIN tags t ON wt.tag_id=t.id
            WHERE douban_id=%s""",(row['douban_id'],)).fetchall()==[(8.5,'测试短评','动画')]
        conn.rollback()
