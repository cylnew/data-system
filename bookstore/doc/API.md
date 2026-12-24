# API 协议与设计边界

除 GET /health 外均为 POST，Content-Type: application/json，请求体必须为对象。
通用响应包含 message（成功为 ok），失败使用非 200 状态码。token 放在同名请求头中。
金额单位是分；page 默认 1，page_size 默认 20，最大 100。时间采用 Flask 的 UTC HTTP-date JSON 表示。

| URL | 必需请求字段 | 认证 | 成功响应/业务说明 |
| --- | --- | --- | --- |
| /auth/register | user_id,password | 无 | 注册；用户名不可复用（含注销用户） |
| /auth/login | user_id,password,terminal | 密码 | token；默认 1 小时有效，多设备可并存 |
| /auth/logout | user_id | token | 仅撤销本 token |
| /auth/password | user_id,oldPassword,newPassword | 旧密码 | 改密后撤销全部 token |
| /auth/unregister | user_id,password | 密码 | 逻辑注销；有余额或未完成买卖订单时返回 409 |
| /auth/me | user_id | token | user_id,balance,created_at |
| /seller/create_store | user_id,store_id | token | 用户可创建多个全站唯一店铺 |
| /seller/add_book | user_id,store_id,book_info,stock_level | 店主 token | 图书元数据首次写入共享书目，店铺价格/库存独立 |
| /seller/add_stock_level | user_id,store_id,book_id,add_stock_level | 店主 token | stock_level；增量非负 |
| /seller/ship | user_id,order_id | 店主 token | paid → shipped |
| /seller/orders | user_id；可选 status,order_id,page,page_size | token | 自己所有店铺订单，total,orders,page,page_size |
| /buyer/add_funds | user_id,password,add_value | 密码 | balance；允许负值提现，但余额不得为负 |
| /buyer/new_order | user_id,store_id,books | token | order_id,total_price；books=[{id,count}] |
| /buyer/payment | user_id,password,order_id | 密码 | 原协议不要求 token；pending → paid |
| /buyer/cancel_order | user_id,order_id | 买家 token | pending → cancelled，返还库存一次 |
| /buyer/receive | user_id,order_id | 买家 token | shipped → received |
| /buyer/orders | user_id；可选 status,order_id,page,page_size | token | 仅自己的订单，含明细、价格快照及状态时间 |
| /search | keyword；可选 field,store_id,page,page_size | 无 | books,total,page,page_size |
| GET /health | 无 | 无 | database=postgresql；执行数据库健康检查 |

book_info：id、title 必填；price 为非负整数，兼容上游空 price 时按 0 处理。
可选 author,publisher,original_title,translator,pub_year,pages,binding,isbn,author_intro,book_intro,content,tags,pictures。
tags 是字符串数组，pictures 是合法 base64 字符串数组；图片解码存独立表，搜索不返回图片大对象。
购买 count 必须大于 0；重复 book_id 合并数量；每单最多 100 条，每种数量不超过 1,000,000。

search.field 可取 all、title、tags、content、book_intro；content 代表目录/正文，
book_intro 代表内容简介。默认 AND 搜索：多个英文词或中文二元词组均须出现。
不做中文语义分词、相关性排序或精确短语检索；以 (book_id,store_id) 稳定排序分页。
结果单位为“店铺中的图书条目”，同一本书在不同店铺有多条记录。
查询 total 与 page 使用同一 REPEATABLE READ 快照。

## 下单、付款、发货、收货示例

```json
POST /buyer/new_order
Header token: <buyer token>
{"user_id":"buyer","store_id":"demo_store","books":[{"id":"1000000","count":2}]}

POST /buyer/payment
{"user_id":"buyer","password":"<password>","order_id":"<returned order_id>"}

POST /seller/ship
Header token: <seller token>
{"user_id":"demo_seller","order_id":"<returned order_id>"}

POST /buyer/receive
Header token: <buyer token>
{"user_id":"buyer","order_id":"<returned order_id>"}
```

## 错误码

| 状态码 | 含义 |
| --- | --- |
| 400 | JSON、参数类型/范围或数据库约束错误 |
| 401 | 用户/密码、token 无效或已过期 |
| 403 | 非店主、非订单所有者 |
| 409 | 不合法状态迁移、订单过期、注销前仍有余额/未完成订单 |
| 413 | 请求体超过 16 MiB |
| 512 | 用户已存在 |
| 513/514 | 店铺不存在/店铺已存在 |
| 515/516 | 图书未在店铺上架/重复上架 |
| 517 | 库存不足 |
| 518 | 订单不存在 |
| 519 | 余额不足 |
| 503 | 数据库暂不可用或连接池超时 |

512～519 延续原作业的 5XX 业务错误约定；新增参数错误和状态冲突使用更明确的 4XX。
重复付款/发货/收货/取消返回 409，不产生重复副作用。下单和余额调整没有请求幂等键，
客户端遇到网络结果不确定时应先查询订单/余额，不应盲目重复提交。
