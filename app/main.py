from __future__ import annotations
import hashlib, hmac, os, secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://douban:douban_dev_password@localhost:5432/douban")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
app = FastAPI(title="豆瓣风格影音社区", description="PostgreSQL 影音书评分与兴趣社区原型", version="1.0.0")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

def db():
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            yield conn
    except psycopg.OperationalError as e:
        raise HTTPException(503, "无法连接 PostgreSQL。请确认数据库已启动并检查 DATABASE_URL。") from e

def pw_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return "pbkdf2_sha256$310000$" + salt.hex() + "$" + digest.hex()

def pw_verify(password: str, stored: str) -> bool:
    try:
        _, rounds, salt, digest = stored.split("$")
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(candidate, digest)
    except (ValueError, TypeError):
        return False

def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def current_user(request: Request, conn=Depends(db)):
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(401, "请先登录")
    row = conn.execute("""SELECT u.id,u.username,u.nickname FROM sessions s JOIN users u ON u.id=s.user_id
                          WHERE s.token_hash=%s AND s.expires_at>now()""", (token_digest(token),)).fetchone()
    if not row:
        raise HTTPException(401, "登录已失效，请重新登录")
    return row

class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=8, max_length=128)
    nickname: str = Field(min_length=1, max_length=60)
class LoginIn(BaseModel):
    username: str
    password: str
class ReviewIn(BaseModel):
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    content: str = Field(default="", max_length=2000)
class StatusIn(BaseModel):
    status: str
class ListIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    is_public: bool = True
class ListItemIn(BaseModel):
    work_id: int
    recommendation: str = Field(default="", max_length=1000)

@app.get("/", response_class=HTMLResponse)
def home():
    return (ROOT / "static" / "index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health(conn=Depends(db)):
    conn.execute("SELECT 1")
    return {"status":"ok", "database":"PostgreSQL"}

@app.post("/api/register", status_code=201)
def register(data: RegisterIn, conn=Depends(db)):
    try:
        row = conn.execute("INSERT INTO users(username,password_hash,nickname) VALUES(%s,%s,%s) RETURNING id,username,nickname,created_at",
                           (data.username, pw_hash(data.password), data.nickname)).fetchone()
        return row
    except psycopg.errors.UniqueViolation as e:
        raise HTTPException(409, "用户名已存在") from e

@app.post("/api/login")
def login(data: LoginIn, response: Response, conn=Depends(db)):
    user = conn.execute("SELECT id,username,nickname,password_hash FROM users WHERE username=%s", (data.username,)).fetchone()
    if not user or not pw_verify(data.password, user["password_hash"]):
        raise HTTPException(401, "用户名或密码错误")
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(%s,%s,%s)",
                 (token_digest(token), user["id"], datetime.now(timezone.utc)+timedelta(days=7)))
    response.set_cookie("session", token, httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=604800)
    return {"id":user["id"], "username":user["username"], "nickname":user["nickname"]}

@app.post("/api/logout")
def logout(request: Request, response: Response, conn=Depends(db)):
    token = request.cookies.get("session")
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash=%s", (token_digest(token),))
    response.delete_cookie("session")
    return {"ok":True}

@app.get("/api/me")
def me(user=Depends(current_user)):
    return user

@app.get("/api/works")
def works(q: str = "", tag: str = "", category: str = "", sort: str = "new", limit: int = 50, offset: int = 0, conn=Depends(db)):
    if category and category not in {"movie","book","tv","music"}: raise HTTPException(400,"分类无效")
    if sort not in {"new","rating","title"}: raise HTTPException(400,"排序方式无效")
    order = {"new":"w.id DESC", "rating":"s.average_rating DESC NULLS LAST,w.title", "title":"w.title"}[sort]
    rows = conn.execute(f"""SELECT w.id,w.douban_id,w.title,w.category,w.release_date,w.creators,w.summary,w.cover_url,
                    s.average_rating,s.rating_count,COALESCE(array_agg(DISTINCT t.name) FILTER(WHERE t.name IS NOT NULL),'{{}}') AS tags
                    FROM works w JOIN work_rating_stats s ON s.work_id=w.id
                    LEFT JOIN work_tags wt ON wt.work_id=w.id LEFT JOIN tags t ON t.id=wt.tag_id
                    WHERE (%s='' OR w.title ILIKE '%%'||%s||'%%') AND (%s='' OR w.category=%s)
                      AND (%s='' OR EXISTS(SELECT 1 FROM work_tags x JOIN tags y ON y.id=x.tag_id WHERE x.work_id=w.id AND y.name=%s))
                    GROUP BY w.id,s.average_rating,s.rating_count ORDER BY {order} LIMIT %s OFFSET %s""",
                    (q,q,category,category,tag,tag,min(max(limit,1),100),max(offset,0))).fetchall()
    return rows

@app.get("/api/works/{work_id}")
def work_detail(work_id: int, conn=Depends(db)):
    item = conn.execute("""SELECT w.*,s.average_rating,s.rating_count,s.stars_1,s.stars_2,s.stars_3,s.stars_4,s.stars_5
        FROM works w JOIN work_rating_stats s ON s.work_id=w.id WHERE w.id=%s""",(work_id,)).fetchone()
    if not item: raise HTTPException(404,"Work not found")
    item["tags"] = conn.execute("SELECT t.name FROM tags t JOIN work_tags wt ON wt.tag_id=t.id WHERE wt.work_id=%s ORDER BY t.name",(work_id,)).fetchall()
    item["reviews"] = conn.execute("""SELECT r.id,r.user_id,u.nickname,r.rating,r.content,r.created_at,r.updated_at,
        COALESCE(l.like_count,0) AS like_count FROM reviews r JOIN users u ON u.id=r.user_id
        LEFT JOIN review_like_counts l ON l.review_id=r.id WHERE r.work_id=%s ORDER BY r.created_at DESC""",(work_id,)).fetchall()
    item["source_comments"] = [r["content"] for r in conn.execute("SELECT content FROM source_comments WHERE work_id=%s ORDER BY content",(work_id,))]
    return item

@app.get("/api/rankings")
def rankings(limit: int=20, conn=Depends(db)):
    return conn.execute("""SELECT w.id,w.title,w.category,s.average_rating,s.rating_count FROM works w
      JOIN work_rating_stats s ON s.work_id=w.id WHERE s.rating_count>0
      ORDER BY s.average_rating DESC,s.rating_count DESC,w.title LIMIT %s""",(min(max(limit,1),100),)).fetchall()

@app.put("/api/works/{work_id}/review")
def save_review(work_id: int, data: ReviewIn, user=Depends(current_user), conn=Depends(db)):
    if data.rating is None and not data.content.strip(): raise HTTPException(400,"Rating or review text is required")
    if not conn.execute("SELECT 1 FROM works WHERE id=%s",(work_id,)).fetchone(): raise HTTPException(404,"Work not found")
    return conn.execute("""INSERT INTO reviews(user_id,work_id,rating,content) VALUES(%s,%s,%s,%s)
        ON CONFLICT(user_id,work_id) DO UPDATE SET rating=excluded.rating,content=excluded.content,updated_at=now()
        RETURNING id,user_id,work_id,rating,content,created_at,updated_at""",(user["id"],work_id,data.rating,data.content.strip())).fetchone()

@app.delete("/api/works/{work_id}/review")
def delete_review(work_id: int, user=Depends(current_user), conn=Depends(db)):
    cur=conn.execute("DELETE FROM reviews WHERE user_id=%s AND work_id=%s",(user["id"],work_id))
    if cur.rowcount==0: raise HTTPException(404,"没有找到自己的评分或短评")
    return {"ok":True}

@app.put("/api/works/{work_id}/status")
def set_status(work_id: int,data: StatusIn,user=Depends(current_user),conn=Depends(db)):
    if data.status not in {"想看","在看","看过"}: raise HTTPException(400,"状态只能是想看、在看或看过")
    if not conn.execute("SELECT 1 FROM works WHERE id=%s",(work_id,)).fetchone(): raise HTTPException(404,"作品不存在")
    return conn.execute("""INSERT INTO work_status(user_id,work_id,status) VALUES(%s,%s,%s)
      ON CONFLICT(user_id,work_id) DO UPDATE SET status=excluded.status,updated_at=now() RETURNING *""",(user["id"],work_id,data.status)).fetchone()

@app.get("/api/me/records")
def my_records(user=Depends(current_user),conn=Depends(db)):
    reviews=conn.execute("SELECT r.*,w.title FROM reviews r JOIN works w ON w.id=r.work_id WHERE r.user_id=%s ORDER BY r.updated_at DESC",(user["id"],)).fetchall()
    statuses=conn.execute("SELECT s.*,w.title FROM work_status s JOIN works w ON w.id=s.work_id WHERE s.user_id=%s ORDER BY s.updated_at DESC",(user["id"],)).fetchall()
    lists=conn.execute("SELECT id,name,description,created_at FROM lists WHERE user_id=%s ORDER BY created_at DESC",(user["id"],)).fetchall()
    return {"reviews":reviews,"statuses":statuses,"lists":lists}

@app.post("/api/lists",status_code=201)
def create_list(data:ListIn,user=Depends(current_user),conn=Depends(db)):
    try: return conn.execute("INSERT INTO lists(user_id,name,description,is_public) VALUES(%s,%s,%s,%s) RETURNING *",(user["id"],data.name,data.description,data.is_public)).fetchone()
    except psycopg.errors.UniqueViolation as e: raise HTTPException(409,"你已经创建了同名片单") from e

@app.get("/api/lists")
def browse_lists(user_id: Optional[int]=None,conn=Depends(db)):
    return conn.execute("""SELECT l.id,l.user_id,u.nickname,l.name,l.description,l.created_at,count(li.work_id)::int AS item_count
      FROM lists l JOIN users u ON u.id=l.user_id LEFT JOIN list_items li ON li.list_id=l.id
      WHERE l.is_public=true AND (%s::bigint IS NULL OR l.user_id=%s) GROUP BY l.id,u.nickname ORDER BY l.created_at DESC""",(user_id,user_id)).fetchall()

@app.get("/api/lists/{list_id}")
def list_detail(list_id:int,request:Request,conn=Depends(db)):
    row=conn.execute("SELECT l.*,u.nickname FROM lists l JOIN users u ON u.id=l.user_id WHERE l.id=%s",(list_id,)).fetchone()
    if not row: raise HTTPException(404,"List not found")
    token=request.cookies.get("session")
    owner=conn.execute("SELECT user_id FROM sessions WHERE token_hash=%s AND expires_at>now()",(token_digest(token),)).fetchone() if token else None
    if not row["is_public"] and (not owner or owner["user_id"]!=row["user_id"]): raise HTTPException(404,"List not found")
    row["items"]=conn.execute("SELECT w.id,w.title,w.category,li.recommendation,li.added_at FROM list_items li JOIN works w ON w.id=li.work_id WHERE li.list_id=%s ORDER BY li.added_at DESC",(list_id,)).fetchall()
    return row

@app.post("/api/lists/{list_id}/items")
def add_list_item(list_id:int,data:ListItemIn,user=Depends(current_user),conn=Depends(db)):
    if not conn.execute("SELECT 1 FROM lists WHERE id=%s AND user_id=%s",(list_id,user["id"])).fetchone(): raise HTTPException(404,"片单不存在或不属于你")
    try: return conn.execute("INSERT INTO list_items(list_id,work_id,recommendation) VALUES(%s,%s,%s) RETURNING *",(list_id,data.work_id,data.recommendation)).fetchone()
    except psycopg.errors.UniqueViolation as e: raise HTTPException(409,"Work already in list") from e
    except psycopg.errors.ForeignKeyViolation as e: raise HTTPException(404,"Work not found") from e

@app.delete("/api/lists/{list_id}/items/{work_id}")
def remove_list_item(list_id:int,work_id:int,user=Depends(current_user),conn=Depends(db)):
    if not conn.execute("SELECT 1 FROM lists WHERE id=%s AND user_id=%s",(list_id,user["id"])).fetchone(): raise HTTPException(404,"片单不存在或不属于你")
    conn.execute("DELETE FROM list_items WHERE list_id=%s AND work_id=%s",(list_id,work_id)); return {"ok":True}

@app.delete("/api/lists/{list_id}")
def delete_list(list_id:int,user=Depends(current_user),conn=Depends(db)):
    cur=conn.execute("DELETE FROM lists WHERE id=%s AND user_id=%s",(list_id,user["id"]))
    if not cur.rowcount: raise HTTPException(404,"片单不存在或不属于你")
    return {"ok":True}

@app.put("/api/reviews/{review_id}/like")
def toggle_like(review_id:int,user=Depends(current_user),conn=Depends(db)):
    if not conn.execute("SELECT 1 FROM reviews WHERE id=%s",(review_id,)).fetchone(): raise HTTPException(404,"Review not found")
    cur=conn.execute("DELETE FROM review_likes WHERE user_id=%s AND review_id=%s",(user["id"],review_id))
    if cur.rowcount: return {"liked":False}
    conn.execute("INSERT INTO review_likes(user_id,review_id) VALUES(%s,%s)",(user["id"],review_id)); return {"liked":True}

@app.put("/api/users/{target_id}/follow")
def toggle_follow(target_id:int,user=Depends(current_user),conn=Depends(db)):
    if target_id==user["id"]: raise HTTPException(400,"不能关注自己")
    if not conn.execute("SELECT 1 FROM users WHERE id=%s",(target_id,)).fetchone(): raise HTTPException(404,"User not found")
    cur=conn.execute("DELETE FROM follows WHERE follower_id=%s AND followed_id=%s",(user["id"],target_id))
    if cur.rowcount: return {"following":False}
    conn.execute("INSERT INTO follows(follower_id,followed_id) VALUES(%s,%s)",(user["id"],target_id)); return {"following":True}

@app.get("/api/users/{user_id}/social")
def social(user_id:int,conn=Depends(db)):
    if not conn.execute("SELECT 1 FROM users WHERE id=%s",(user_id,)).fetchone(): raise HTTPException(404,"User not found")
    following=conn.execute("SELECT u.id,u.username,u.nickname,f.created_at FROM follows f JOIN users u ON u.id=f.followed_id WHERE f.follower_id=%s ORDER BY f.created_at DESC",(user_id,)).fetchall()
    followers=conn.execute("SELECT u.id,u.username,u.nickname,f.created_at FROM follows f JOIN users u ON u.id=f.follower_id WHERE f.followed_id=%s ORDER BY f.created_at DESC",(user_id,)).fetchall()
    return {"following":following,"followers":followers}

@app.get("/api/me/feed")
def feed(user=Depends(current_user),conn=Depends(db)):
    return conn.execute("""SELECT r.id,r.user_id,u.nickname,r.work_id,w.title,r.rating,r.content,r.created_at
      FROM follows f JOIN reviews r ON r.user_id=f.followed_id JOIN users u ON u.id=r.user_id JOIN works w ON w.id=r.work_id
      WHERE f.follower_id=%s ORDER BY r.created_at DESC LIMIT 100""",(user["id"],)).fetchall()

