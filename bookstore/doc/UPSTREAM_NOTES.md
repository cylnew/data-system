# 原始资料与测试问题记录

来源：https://gitea.shuishan.net.cn/10225501413/CDMS.Xuan_ZHOU.2025Autumn.DaSE

固定版本：8440d3063b6abd47e948d1841fc427d4fffa34f3。
未读取、复制参考 be 后端的实现。原始接口文档和前端测试作为兼容性规范。

1. **book.db 为 0 字节**：直接运行图书相关测试抛出 no such table: book。
   解决：提供有完整表结构的 200 条合成样本和可复现生成脚本；不修改教师测试。
2. **默认 Use_Large_DB=True，但没有 book_lx.db**：配置改为 False，使用本地小数据集。
3. **test_add_funds 要求负充值成功**：明确解释为余额调整/提现，增加非负余额约束与测试。
4. **fe/access/book.py 没有显式关闭 SQLite 连接**：Python 3.14 会产生 ResourceWarning。
   保持上游代码不变，报告如实保留此警告；后端 PostgreSQL 连接由池上下文正确归还。
5. **原始 benchmark 不充分校验业务成功数**：新 benchmark.py 对每笔响应、订单状态及
   最终余额作强断言，保留逐笔耗时，独立于原始 benchmark 的汇总算法。
6. **原 conftest 依赖旧 Werkzeug shutdown**：改为测试夹具拥有 make_server 对象，
   teardown 主动 shutdown，无公开 /shutdown 后门，不必降级 Flask。

这些是本地分析和修复记录；未向教师仓库提交 issue/PR，因此报告不申领提 bug/PR 加分。

用户提供的“大作业”目录是 MongoDB 问卷系统，与书店不同。本项目不能宣称对一个已有
MongoDB 书店直接做了代码迁移；报告给出文档式建模到关系建模的映射、取舍及独立实现。
