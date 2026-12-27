# 新豆瓣：PostgreSQL 影音书评分与兴趣社区

## 功能

- PostgreSQL 作为唯一业务数据库；电影/图书/剧集/音乐作品浏览、名称搜索、标签筛选与作品详情。
- 注册、登录、退出；PBKDF2 密码派生值与 HttpOnly 会话 Cookie。
- 每位用户对每部作品维护一条 1–5 星评分/短评，可更新或删除；标记想看、在看、看过。
- 高分榜、均分/人数/星级分布；公开片单及推荐语；短评点赞/取消、关注/取消、粉丝/关注列表和关注动态 API。
- 提供豆瓣公开 subject 元数据采集与清洗导入脚本，受访问控制或被拒绝时应停止。

## Windows 本机 PostgreSQL 启动

本机已有 douban 数据库且导入过最终样本时，可直接执行下面的 Python 启动命令。首次安装请选择本机 PostgreSQL 或下方 Docker 其中一种方式。

在 SQL Shell 中以 postgres 登录，首次建库时执行以下 SQL。已有同名角色和数据库可跳过创建步骤。

```sql
CREATE ROLE douban LOGIN PASSWORD 'douban_dev_password';
CREATE DATABASE douban OWNER douban ENCODING 'UTF8';
```

进入解压后的 douban_system 目录，在 PowerShell 下执行以下命令。使用 Python 3.10 及以上版本，需确保 psql 在 PATH 中。SQL 文件按 UTF-8 读取，先建表再导入样本。两个新增测试需要数据库用户具备在当前库创建模式的权限，建库时指定的所有者具备该权限。

```powershell
$env:PGCLIENTENCODING="UTF8"
psql -h localhost -U douban -d douban -v ON_ERROR_STOP=1 -1 -f schema.sql -f seed.sql
```

在同一目录安装依赖并启动。若已有可用的 Python 环境，可直接运行 python -m uvicorn app.main:app。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000 ，使用 demo 和 demo12345 登录。在账户区域展开个人评价、关注和粉丝。创建片单后打开作品详情添加推荐语，再点击片单名称查看或移除作品。公开片单允许其他用户查看，仅创建者能删除或移除内容。

## Docker 启动（可选）

需要 Python 3.10+、Docker Desktop 已启动且可在 PowerShell 执行 `docker compose`。

```powershell
# 在解压后的 douban_system 目录运行
Copy-Item .env.example .env
# 首次启动会执行 schema.sql 和 seed.sql

docker compose up -d
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL="postgresql://douban:douban_dev_password@localhost:5432/douban"
uvicorn app.main:app --reload
```

浏览器访问 `http://127.0.0.1:8000`；交互式 API 文档在 `/docs`。本地体验账号：`demo` / `demo12345`、`demo2` / `demo12345`。仅用于本地演示，正式部署前应修改密码。首次启动遇到 PowerShell 脚本策略阻止激活时，可直接用 `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` 和 `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`。本机已有 PostgreSQL 时，先创建数据库/用户并执行 `psql -d douban -f schema.sql`、`psql -d douban -f seed.sql`，再设置 `DATABASE_URL`。

`schema.sql`/`seed.sql` 只在 PostgreSQL 数据卷首次初始化时自动执行。需要彻底重置演示库时（会删除该 Compose 卷中的全部数据）：

```powershell
docker compose down -v
docker compose up -d
```

## 豆瓣元数据抓取与导入

仓库的 `seed.sql` 包含少量可离线演示的作品基础信息，种子 SQL 另写入两组本地演示账号及合成评分/短评，明确不是豆瓣用户内容。抓取公开页面前先检查豆瓣条款及 robots 策略；不要高频访问、绕过登录/验证码或抓取个人敏感信息。

```powershell
python scripts/scrape_douban.py "https://movie.douban.com/subject/1292052/" "https://movie.douban.com/subject/1292063/" --output scraped_works.json --delay 3
python scripts/import_scraped.py scraped_works.json
```

若豆瓣返回 403/验证码/访问限制，停止抓取并保留演示样例；脚本不尝试绕过限制。导入使用唯一豆瓣 ID 更新条目，并将标签写入规范化关联表。

## 测试

```powershell
$env:DATABASE_URL="postgresql://douban:douban_dev_password@localhost:5432/douban"
python -B -m pytest -q
```

测试需先启动并初始化 PostgreSQL。详细测试步骤、预期和执行状态见 `docs/TEST_CASES.md`。如果只检查 Python 语法，可运行 `python -m compileall app scripts tests`，但这不替代数据库/API 集成测试。

## 交付文件

- `schema.sql`, `seed.sql`: PostgreSQL 表、约束、索引、统计视图及离线示例作品。
- `app/main.py`, `static/index.html`: FastAPI 后端和极简单页。
- `scripts/`: 公开元数据采集与规范化入库。
- `docs/DATABASE_DESIGN.md`: 关系、ER 图、约束和统计方案。
- `docs/TEST_CASES.md`: 测试输入、预期、结果状态。
- `docs/PROJECT_REPORT.md`, `docs/AI_USAGE.md`: 项目报告和真实 AI 使用过程说明。

## 本机复现与数据来源

在 douban_system 目录使用已配置的本机 PostgreSQL。安装依赖后，对已有库重跑 schema.sql 即可增加来源字段。新库再执行 seed.sql。仅旧库存在乱码状态约束时执行 scripts/repair_status.sql。本机已完成修复。

```powershell
python -m pip install -r requirements.txt
python scripts/import_scraped.py top250.json
python -B -m pytest -q
python -m uvicorn app.main:app --port 8000
```

浏览器打开 http://127.0.0.1:8000 ，用 demo / demo12345 登录，搜索千与千寻，查看来源评分和站内统计，再修改状态并查看个人记录。

2026-12-27 核对了 8 部电影，每部有 1 个十分制豆瓣评分和 3 条公开短评，共 24 条。每部取 3 条是本项目的抽样方案。5 部作品最初参考豆瓣电影 Top 250 首页，随后通过浏览器核对影片页面，选取公开短评。肖申克的救赎使用短评页，其他 7 部使用作品页。top250.json 保存完整样本，comments_url 指向采集页，comment_ids 与 comments 依次对应。日期、简介沿用本地种子数据，6 条站内演示评价为合成数据。豆瓣短评与站内评价分开存储，外部评分不计入本站五星统计。

全新数据库依次执行 schema.sql 和 seed.sql 即可加载全部样本。旧版本升级时也请按此顺序执行一次，以修正《阿甘正传》和《勇敢的心》的来源编号。JSON 导入命令可用于重复导入验证。
