# Bookstore II：PostgreSQL 书店后端

独立编写的 Flask + PostgreSQL 实现，覆盖原始 60% 基础功能和 40% 扩展功能；无需页面。
原始作业要求保留在上一级 `README.md`。报告在 `doc/REPORT.pdf` 和 `doc/REPORT.md`。

## 快速运行（本机 Windows）

在 **project2_1** 目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bookstore\requirements.txt
.\.venv\Scripts\python.exe bookstore\script\local_db.py start --pg-bin 'D:\postgreSQL\14\bin'
cd bookstore
..\.venv\Scripts\python.exe -m be.serve
```

本机实测 Python 3.14.0、PostgreSQL 18.6，接口监听 `http://127.0.0.1:5000`。
`D:\postgreSQL\14` 是本机安装目录名，二进制实际版本为 **18.6**。
原文推荐的 Python 3.6/3.7 已不适合本项目依赖；本项目使用 Python 3.11+，实际验证版本见报告。

`local_db.py` 为本作业单独初始化 `.runtime/pgdata`，只监听 127.0.0.1:55432；
随机数据库密码写入 `bookstore/.env`，启用 SCRAM，不修改系统数据库服务。
再次运行 start 可复用已有实例，停止使用：

```powershell
..\.venv\Scripts\python.exe script\local_db.py stop
```

其他机器可自行创建 PostgreSQL 数据库，将 `.env.example` 复制为 `.env` 并设置 DATABASE_URL。
数据库角色需要在专用数据库中创建 schema/table/index 的权限；测试只删除自己生成的随机 schema。
可选 `compose.yaml` 提供 PostgreSQL 18 容器配置（本次未运行 Docker 路径）：先设置
`POSTGRES_PASSWORD`，执行 `docker compose up -d`，再将同一密码和端口填入 `.env`。

## 测试与证据

在 bookstore 目录：

```powershell
.\script\test.ps1 -q
..\.venv\Scripts\python.exe script\verify_upstream.py
..\.venv\Scripts\python.exe script\benchmark.py
```

Linux/macOS：在环境中安装依赖、设置 DATABASE_URL 后执行 `bash script/test.sh -q`。
测试会自动启动随机端口的 HTTP 服务、定时取消线程，并使用独立 PostgreSQL schema；
不要求先启动 `be.serve`，不清空业务库。测试结束关闭服务并清理测试 schema。

- `reports/junit.xml`：完整测试结果。
- `reports/coverage.json`、`reports/htmlcov/index.html`：覆盖率。
- `reports/benchmark.json`：独立性能实验、逐笔原始耗时和 EXPLAIN ANALYZE。
- `doc/upstream-manifest.json`：教师测试、客户端和 benchmark 共 22 个 Python 文件的 SHA-256。
- `doc/UPSTREAM_NOTES.md`：上游数据及测试问题，未向外部提交 bug 或 PR。

**没有复制参考项目的 be 后端代码。** `fe/test`、`fe/access`、`fe/bench` 保持教师版本逐字节不变；
只调整了允许修改的 `fe/conf.py` 与 `fe/conftest.py`，另新增项目级测试启动配置。
原始 benchmark 调整为 2 会话 × 20 请求、每店 20 本、4 店、4 买家，属于小规模兼容性测试。

## 数据来源与导入

指定教师仓库 commit `8440d3063b6abd47e948d1841fc427d4fffa34f3` 的 `book.db` 大小为 **0 字节**。
因此交付的 `fe/data/book.db` 是由 `script/make_sample_data.py` 生成的 **200 条合成样本**，
不是豆瓣真实书目。原有测试仍直接读取该 SQLite 输入文件；后端业务读写全部使用 PostgreSQL。

导入业务数据库（会提示设置/输入该卖家密码）：

```powershell
..\.venv\Scripts\python.exe script\import_catalog.py --seller demo_seller --store demo_store
```

脚本支持将同 schema 的真实 `book.db` 用 `--source` 导入；不会覆盖已有店铺书目，重复执行会跳过已上架条目。
图书元数据按 book_id 全站共享，首次入库内容为准；各店价格、库存独立。
图片经 base64 解码后存入 PostgreSQL BYTEA（独立表），大段文字使用 TEXT/TOAST。

## 功能和接口

完整协议见 `doc/API.md`，原始协议保存在 `doc/auth.md`、`doc/buyer.md`、`doc/seller.md`。

- 账户：注册、登录、多会话、登出、改密撤销会话、注销、余额查询。
- 卖家：多店铺、上架、加库存、发货、店铺订单查询。
- 买家：余额调整、下单、付款、主动取消、收货、分页历史订单。
- 搜索：全站/店内、标题/标签/目录内容/简介，英文词和中文二元词组，GIN 全文索引。
- 超时：默认 30 分钟，服务内每 5 秒巡检；独立 worker 可通过 `python -m be.worker` 运行。

正常订单状态为 `pending → paid → shipped → received`；pending 可变为 cancelled。
只允许未支付订单取消；已支付退款未在作业要求范围内。
所有金额为整数“分”，库存和购买数量为整数；不使用浮点金额。

教师测试要求支持负数 add_value，因此该接口明确作为“余额调整/提现”演示接口，禁止余额小于 0。
充值为课程模拟账户，不对接真实支付。HTTP 服务用于本地课程验收。

## 提交前

在 `doc/student.json` 填学号、姓名、小组分工，再执行：

```powershell
..\.venv\Scripts\python.exe script\build_report.py
..\.venv\Scripts\python.exe script\package.py
```

未填写身份信息时使用“待填写”占位，压缩包明确标为待补充；不会虚构组员或身份。
打包不包含 `.env`、`.venv`、数据库运行目录、参考仓库和缓存，包含代码、合成样本、报告及验证证据。
命名遵循作业原文 `2025_autumn_ECNU_PJ2_学号_姓名.zip`（年份取作业原文，不擅自改动）。
