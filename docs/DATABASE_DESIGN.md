# 数据库设计说明

## 1. 业务实体与拆表理由

- `users` 保存账号身份；密码只保存 PBKDF2 派生值，不保存明文。
- `works` 保存作品主体，`tags` 保存可复用标签；`work_tags` 将作品与标签拆成多对多关联，避免在作品行里塞逗号分隔值。
- `reviews` 将同一用户对同一作品的星级评分和短评作为一条可编辑贡献。`work_status` 独立保存“想看/在看/看过”，允许没有评分的状态标记。
- `lists` 保存用户自定义片单，`list_items` 保存作品及推荐语。独立关联表保证作品可加入多个片单，并可在删除片单时级联清理。
- `review_likes` 与 `follows` 分别表示点赞与关注的多对多关系。
- `sessions` 只保存随机会话令牌的 SHA-256 摘要和有效期。

## 2. ER 图

```mermaid
erDiagram
  WORKS ||--o{ SOURCE_COMMENTS : contains
  USERS ||--o{ SESSIONS : authenticates
  USERS ||--o{ REVIEWS : writes
  WORKS ||--o{ REVIEWS : receives
  USERS ||--o{ WORK_STATUS : marks
  WORKS ||--o{ WORK_STATUS : status
  WORKS ||--o{ WORK_TAGS : has
  TAGS ||--o{ WORK_TAGS : labels
  USERS ||--o{ LISTS : creates
  LISTS ||--o{ LIST_ITEMS : contains
  WORKS ||--o{ LIST_ITEMS : included
  USERS ||--o{ REVIEW_LIKES : likes
  REVIEWS ||--o{ REVIEW_LIKES : receives
  USERS ||--o{ FOLLOWS : follower
  USERS ||--o{ FOLLOWS : followed
```

## 3. 表结构概要

| 表 | 主键 | 主要字段/约束 | 关系 |
|---|---|---|---|
| users | id | username UNIQUE NOT NULL, password_hash, nickname | 1:N reviews/lists/status |
| works | id | douban_id UNIQUE, title NOT NULL, category CHECK | 1:N reviews/status; N:M tags/lists |
| tags | id | name UNIQUE NOT NULL | N:M works |
| work_tags | (work_id, tag_id) | 两侧外键，级联删除 | 作品-标签桥表 |
| reviews | id | rating CHECK 1..5，可空；(user_id,work_id) UNIQUE；必须有评分或文字 | 用户对作品最多一条 |
| work_status | (user_id,work_id) | status CHECK 三种值 | 用户作品状态 |
| lists | id | user_id FK, UNIQUE(user_id,name) | 用户 1:N 片单 |
| list_items | (list_id,work_id) | recommendation, 外键级联 | 片单-作品桥表 |
| review_likes | (user_id,review_id) | 联合主键防重复点赞 | 点赞关系 |
| follows | (follower_id,followed_id) | 联合主键；CHECK 禁止自己关注 | 用户关注关系 |
| source_comments | (work_id, content) | 公开短评正文，同片去重 | 作品 1:N 来源短评 |
| sessions | token_hash | 过期时间索引，令牌摘要作主键 | 用户 1:N 会话 |


## 4. 字段字典

以下字段与约束来自 PostgreSQL 执行 schema.sql 后的系统目录。必填指数据库不允许 NULL，具有默认值的字段可以在插入时省略。联合主键中的各列共同唯一。所有外键采用级联删除。带时区时间戳表示一个时间点，显示时按客户端时区换算。

### users

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|id|bigint|是|自增|本表记录编号|
|username|character varying(40)|是|—|登录名|
|password_hash|text|是|—|密码派生值及盐和迭代参数|
|nickname|character varying(60)|是|—|公开昵称|
|created_at|timestamp with time zone|是|now()|创建时间|

- `UNIQUE (username)`
- `PRIMARY KEY (id)`

### sessions

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|token_hash|character(64)|是|—|会话令牌摘要|
|user_id|bigint|是|—|关联用户编号|
|expires_at|timestamp with time zone|是|—|会话有效期截止时间|
|created_at|timestamp with time zone|是|now()|创建时间|

- `PRIMARY KEY (token_hash)`
- `FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE`

### works

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|id|bigint|是|自增|本表记录编号|
|douban_id|character varying(32)|否|—|豆瓣条目编号|
|title|character varying(240)|是|—|作品名称|
|category|character varying(20)|是|—|作品类别|
|release_date|date|否|—|上映或发行日期|
|creators|text|是|''::text|导演或作者的展示文本|
|summary|text|是|''::text|作品简介|
|cover_url|text|否|—|封面地址|
|source_url|text|否|—|作品来源地址|
|created_at|timestamp with time zone|是|now()|创建时间|
|source_rating|numeric(3,1)|否|—|豆瓣十分制评分快照|
|source_quote|text|否|—|榜单短句|

- `UNIQUE (douban_id)`
- `PRIMARY KEY (id)`
- `CHECK (((category)::text = ANY ((ARRAY['movie'::character varying, 'book'::character varying, 'tv'::character varying, 'music'::character varying])::text[])))`
- `CHECK (((source_rating >= (0)::numeric) AND (source_rating <= (10)::numeric)))`

### tags

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|id|bigint|是|自增|本表记录编号|
|name|character varying(60)|是|—|名称|

- `UNIQUE (name)`
- `PRIMARY KEY (id)`

### work_tags

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|work_id|bigint|是|—|关联作品编号|
|tag_id|bigint|是|—|关联标签编号|

- `PRIMARY KEY (work_id, tag_id)`
- `FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE`
- `FOREIGN KEY (work_id) REFERENCES works(id) ON DELETE CASCADE`

### source_comments

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|work_id|bigint|是|—|关联作品编号|
|content|text|是|—|短评正文|

- `PRIMARY KEY (work_id, content)`
- `FOREIGN KEY (work_id) REFERENCES works(id) ON DELETE CASCADE`
- `CHECK (((length(TRIM(BOTH FROM content)) >= 1) AND (length(TRIM(BOTH FROM content)) <= 500)))`

### reviews

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|id|bigint|是|自增|本表记录编号|
|user_id|bigint|是|—|关联用户编号|
|work_id|bigint|是|—|关联作品编号|
|rating|smallint|否|—|站内整数星级|
|content|text|是|''::text|短评正文|
|created_at|timestamp with time zone|是|now()|创建时间|
|updated_at|timestamp with time zone|是|now()|最近修改时间|

- `UNIQUE (user_id, work_id)`
- `PRIMARY KEY (id)`
- `FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE`
- `FOREIGN KEY (work_id) REFERENCES works(id) ON DELETE CASCADE`
- `CHECK (((rating IS NOT NULL) OR (length(TRIM(BOTH FROM content)) > 0)))`
- `CHECK (((rating >= 1) AND (rating <= 5)))`

### work_status

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|user_id|bigint|是|—|关联用户编号|
|work_id|bigint|是|—|关联作品编号|
|status|character varying(12)|是|—|用户的观看状态|
|updated_at|timestamp with time zone|是|now()|最近修改时间|

- `PRIMARY KEY (user_id, work_id)`
- `FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE`
- `FOREIGN KEY (work_id) REFERENCES works(id) ON DELETE CASCADE`
- `CHECK (((status)::text = ANY ((ARRAY['想看'::character varying, '在看'::character varying, '看过'::character varying])::text[])))`

### lists

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|id|bigint|是|自增|本表记录编号|
|user_id|bigint|是|—|关联用户编号|
|name|character varying(120)|是|—|名称|
|description|text|是|''::text|片单简介|
|is_public|boolean|是|true|是否公开|
|created_at|timestamp with time zone|是|now()|创建时间|

- `UNIQUE (user_id, name)`
- `PRIMARY KEY (id)`
- `FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE`

### list_items

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|list_id|bigint|是|—|片单编号|
|work_id|bigint|是|—|关联作品编号|
|recommendation|text|是|''::text|收录作品的推荐语|
|added_at|timestamp with time zone|是|now()|加入片单时间|

- `PRIMARY KEY (list_id, work_id)`
- `FOREIGN KEY (list_id) REFERENCES lists(id) ON DELETE CASCADE`
- `FOREIGN KEY (work_id) REFERENCES works(id) ON DELETE CASCADE`

### review_likes

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|user_id|bigint|是|—|关联用户编号|
|review_id|bigint|是|—|被点赞的评价编号|
|created_at|timestamp with time zone|是|now()|创建时间|

- `PRIMARY KEY (user_id, review_id)`
- `FOREIGN KEY (review_id) REFERENCES reviews(id) ON DELETE CASCADE`
- `FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE`

### follows

|字段|类型|必填|默认值|含义|
|---|---|---|---|---|
|follower_id|bigint|是|—|发起关注者|
|followed_id|bigint|是|—|被关注者|
|created_at|timestamp with time zone|是|now()|创建时间|

- `PRIMARY KEY (follower_id, followed_id)`
- `FOREIGN KEY (followed_id) REFERENCES users(id) ON DELETE CASCADE`
- `FOREIGN KEY (follower_id) REFERENCES users(id) ON DELETE CASCADE`
- `CHECK ((follower_id <> followed_id))`

## 5. 查询路径与索引

主键和 UNIQUE 自动建立唯一 B 树索引。联合索引的列顺序取决于查询入口，例如 follows 主键支持从关注者找被关注者，查询粉丝则从另一端进入。

|索引|查询用途与边界|
|---|---|
|idx_works_title_lower|适合 lower(title) 等值检索。当前关键词使用 ILIKE 包含匹配，普通 B 树无法有效支持前置通配符，小样本允许顺序扫描。|
|idx_works_category|类别等值过滤，类别区分度低时优化器可能选择顺序扫描。|
|idx_work_tags_tag|从标签反查作品，补充主键按作品查标签的方向。|
|idx_reviews_work_time|按作品和时间倒序查看短评。|
|idx_reviews_user_time|查询某用户近期发布的评价，支持关注动态。个人记录按更新时间排列时仍可能需要排序。|
|idx_lists_user_created|按创建者列出最新片单。|
|idx_review_likes_review|按评价聚合点赞数，支持删除评价时查找关联行。|
|idx_follows_followed|按被关注者查粉丝。|
|idx_sessions_expiry|筛选过期会话，登录验证按令牌摘要主键查找。|

## 6. 统计规则与数据一致性

作品通过 LEFT JOIN 保留尚无人评价的记录。work_rating_stats 以作品编号分组，使用 ROUND(AVG(rating),2) 和 COUNT(rating)，再用五个 FILTER 统计各星人数。空星级不计入分母。无人评分时均分为 NULL、人数为 0，榜单排除这类作品。榜单先按均分降序，再按人数降序、标题升序排列。

例如甲给 5 星、乙只写文字，均分为 5，人数为 1。乙改为 2 星后均分为 3.5，二星和五星各 1 人。删除甲的评价后只剩 2 星，删除乙的评价后恢复为零人。普通视图按当前事务可见数据重算，避免了维护缓存列时的同步问题。review_like_counts 统计非空点赞用户编号，未获赞的评价返回 0。

保存评价用用户和作品的唯一键执行 ON CONFLICT 更新，保留原评价编号及点赞。删除评价级联移除点赞。删除片单只删除对应成员关系，作品可同时属于其他片单。删除用户会清理其会话、作品记录、片单及双向关注关系。用户名唯一，昵称允许重复。

## 7. 采集与导入

初始样本聚焦电影。top250.json 记录来源网址、采集日期和评论编号，供复核。清洗后以豆瓣编号识别作品，以标签名称复用标签，用作品编号和正文去重来源短评。同片完全相同的正文会合并，因此这张表只用于抽样展示。站内评价关联真实站内账号，支持编辑、点赞和动态查询。外部十分制评分及短评独立展示，不参与站内五星统计。

导入脚本在同一事务内写入作品、标签、关联行和来源短评，失败时回滚。作品编号、标签名和关联表主键使同一快照可以重复导入。导入采用合并方式，旧标签和旧短评不会因新快照缺少该项而被自动删除。
