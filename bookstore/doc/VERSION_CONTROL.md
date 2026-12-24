# 本地版本控制记录

工作分支：`codex/bookstore-postgresql`。

实现提交：`ecbc425` — Implement PostgreSQL bookstore with transactional orders and integration tests。

该提交包括独立后端、关系模式、教师兼容层、新增测试和复现脚本；随后文档提交补入
实测输出、PDF/Markdown 报告、原始文件哈希清单及交付说明。

所有提交仅涉及 `AllStuRead/project2_1`，没有纳入仓库外层原有未跟踪文件。
提交作者标为 Codex，不冒用尚未填写的学生姓名。没有推送远端或提交作业平台。

原始书店参考仓库版本为 `8440d3063b6abd47e948d1841fc427d4fffa34f3`。
项目根 `.gitattributes` 禁用教师 Python 文件的换行转换，以保持跨平台逐字节哈希一致。

复核：在项目根执行 `git log --oneline -- .`、`git status --short -- .`。
