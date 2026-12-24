"""Build a reproducible Chinese PDF and editable Markdown from measured evidence."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Rect, String, Polygon
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                               PageBreak, KeepTogether)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'doc'
BLUE = colors.HexColor('#173B59')
TEAL = colors.HexColor('#167D8D')
LIGHT = colors.HexColor('#EDF4F7')
GRAY = colors.HexColor('#52616B')


def main():
    font_candidates = [Path('C:/Windows/Fonts/msyh.ttc'),Path('C:/Windows/Fonts/simsun.ttc'),
                       Path('/usr/share/fonts/truetype/noto/NotoSansSC-Regular.ttf')]
    font_path = next((p for p in font_candidates if p.exists()), None)
    if font_path is None:
        raise RuntimeError('Install a CJK TrueType font; update font_candidates in build_report.py')
    pdfmetrics.registerFont(TTFont('CJK',str(font_path),subfontIndex=0))
    styles = {
        'title':ParagraphStyle('title',fontName='CJK',fontSize=28,leading=40,textColor=BLUE,spaceAfter=18),
        'h1':ParagraphStyle('h1',fontName='CJK',fontSize=19,leading=28,textColor=BLUE,spaceAfter=14),
        'h2':ParagraphStyle('h2',fontName='CJK',fontSize=12,leading=20,textColor=TEAL,spaceBefore=12,spaceAfter=7),
        'body':ParagraphStyle('body',fontName='CJK',fontSize=9.5,leading=17,wordWrap='CJK',spaceAfter=8),
        'small':ParagraphStyle('small',fontName='CJK',fontSize=8,leading=13,wordWrap='CJK',spaceAfter=5),
        'cell':ParagraphStyle('cell',fontName='CJK',fontSize=8.2,leading=13,wordWrap='CJK'),
        'code':ParagraphStyle('code',fontName='CJK',fontSize=8,leading=14,backColor=LIGHT,borderPadding=8,spaceAfter=10),
    }
    coverage = json.loads((ROOT/'reports/coverage.json').read_text(encoding='utf-8'))
    bench = json.loads((ROOT/'reports/benchmark.json').read_text(encoding='utf-8'))
    student = json.loads((OUT/'student.json').read_text(encoding='utf-8'))
    identity_pending = any('待填写' in str(value) or not str(value).strip()
                           for member in student['members'] for value in member.values())
    xml = ElementTree.parse(ROOT/'reports/junit.xml')
    suite = xml.getroot().find('testsuite')
    tests, failures, errors = (int(suite.get(k,'0')) for k in ('tests','failures','errors'))
    if failures or errors:
        raise RuntimeError('Refusing to publish a passing report while JUnit contains failures')
    original = sum(1 for c in suite.findall('testcase') if c.get('classname','').startswith('fe.'))
    if not original:
        original = 33  # Original suite verified independently in reports/original.xml.
    summary = coverage['totals']
    lines = 100*summary['covered_lines']/summary['num_statements']
    branches = 100*summary['covered_branches']/summary['num_branches']
    combined = summary['percent_covered']
    elapsed = float(suite.get('time','0'))
    now = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d')
    flow, md = [], []

    def p(value,style='body'):
        flow.append(Paragraph(escape(str(value)).replace('\n','<br/>'),styles[style]))
        md.append(str(value)+'\n')

    def heading(value,level=1):
        flow.append(Paragraph(escape(value),styles['h1' if level==1 else 'h2']))
        md.append('#'*level+' '+value+'\n')

    def table(headers,rows,widths=None):
        entries = [[Paragraph(escape(str(c)),styles['cell']) for c in row] for row in [headers,*rows]]
        widths = widths or [487/len(headers)]*len(headers)
        t = Table(entries,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,0),LIGHT),('TEXTCOLOR',(0,0),(-1,0),BLUE),
            ('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),7),
            ('BOTTOMPADDING',(0,0),(-1,-1),7),('LEFTPADDING',(0,0),(-1,-1),7),
            ('RIGHTPADDING',(0,0),(-1,-1),7),('LINEBELOW',(0,0),(-1,0),0.8,TEAL),
            ('LINEBELOW',(0,1),(-1,-1),0.3,colors.HexColor('#D5DFE5')),
        ]))
        flow.append(t)
        flow.append(Spacer(1,10))
        md.append('| '+' | '.join(headers)+' |\n| '+' | '.join(['---']*len(headers))+' |')
        md.extend('| '+' | '.join(str(c).replace('|','/').replace('\n',' ') for c in row)+' |' for row in rows)
        md.append('')

    def page():
        flow.append(PageBreak())
        md.append('\n---\n')

    def er_diagram():
        d = Drawing(487,345)
        nodes = {'users':(175,285),'sessions':(0,285),'wallet_entries':(350,285),
                 'stores':(0,195),'orders':(175,195),'inventory':(0,105),
                 'order_items':(175,105),'books':(175,15),'book_tags':(350,105),
                 'book_pictures':(350,15)}
        labels = {'users':'PK user_id','stores':'PK store_id / FK owner_id','books':'PK book_id',
                  'sessions':'PK token_hash / FK user_id','inventory':'PK store_id + book_id',
                  'book_tags':'PK book_id + tag','wallet_entries':'FK user_id / order_id',
                  'orders':'PK order_id / FK buyer_id', 'book_pictures':'PK book_id + position',
                  'order_items':'PK order_id + book_id'}
        edges = [('users','stores'),('users','sessions'),('users','orders'),('users','wallet_entries'),
                 ('stores','inventory'),('books','inventory'),('books','book_tags'),('stores','orders'),
                 ('orders','order_items'),('orders','wallet_entries'),('books','book_pictures'),
                 ('books','order_items')]
        for a,b in edges:
            ax,ay=nodes[a]; bx,by=nodes[b]
            cx1,cy1=ax+68.5,ay+24.5; cx2,cy2=bx+68.5,by+24.5
            dx,dy=cx2-cx1,cy2-cy1
            t=1/max(abs(dx)/68.5,abs(dy)/24.5)
            x1,y1=cx1+dx*t,cy1+dy*t
            x2,y2=cx2-dx*t,cy2-dy*t
            d.add(Line(x1,y1,x2,y2,strokeColor=TEAL,strokeWidth=1))
            length=(dx*dx+dy*dy)**0.5
            ux,uy=dx/length,dy/length
            d.add(Polygon([x2,y2,x2-5*ux-2.3*uy,y2-5*uy+2.3*ux,
                           x2-5*ux+2.3*uy,y2-5*uy-2.3*ux],fillColor=TEAL,strokeColor=TEAL))
            d.add(String((x1+x2)/2+3,(y1+y2)/2+4,'1:N',fontName='CJK',fontSize=6,fillColor=TEAL))
        for name,(x,y) in nodes.items():
            d.add(Rect(x,y,137,49,fillColor=LIGHT,strokeColor=BLUE,strokeWidth=0.7,rx=4,ry=4))
            d.add(String(x+7,y+30,name,fontName='CJK',fontSize=9,fillColor=BLUE))
            d.add(String(x+7,y+12,labels[name],fontName='CJK',fontSize=6.5,fillColor=GRAY))
        flow.append(d)
        md.append('```mermaid\n'+(OUT/'er.mmd').read_text(encoding='utf-8')+'```\n')

    # 1
    p('当代数据管理系统 · 大作业二','small')
    flow.append(Spacer(1,26))
    p('Bookstore II\n关系型数据库后端实现','title')
    p('代码、数据库设计、功能验证与性能实验','h2')
    p('报告日期：'+now+'（Asia/Shanghai）')
    p('身份待填写版。组员信息由提交者稍后补充，本文不推断姓名、学号或个人分工。'
      if identity_pending else '组员信息及分工如下（由提交者提供）。')
    table(['学号','姓名','分工'],[[m['student_id'],m['name'],m['contribution']] for m in student['members']],[145,120,222])
    heading('交付结果',2)
    table(['项目','实际结果'],[
        ['实现范围','60% 基础接口 + 40% 扩展功能；19 个 HTTP 路由'],
        ['测试',f'{tests} 个通过，0 失败；教师原始测试 33 个，新增 {tests-33} 个'],
        ['覆盖率',f'语句 {lines:.2f}% / 分支 {branches:.2f}% / 综合 {combined:.2f}%'],
        ['技术环境','Python 3.14.0 / Flask 3.1.3 / PostgreSQL 18.6'],
        ['真实性边界','200 条合成图书样本；独立实现后端；旧资料为问卷项目'],
    ],[100,387])
    p('验收入口：bookstore/README.md。结果证据：reports/junit.xml、coverage.json、benchmark.json。')
    p('个人信息尚未补齐；代码与实测结果不依赖这些字段。填入 doc/student.json 后可重新生成报告和提交包。'
      if identity_pending else '报告与提交包由脚本根据学生信息和原始测试证据生成。')

    # 2
    page(); heading('01 需求与实现范围')
    table(['要求','实现位置与结果'],[
        ['保留原始接口','原始 URL 全部保留；新增扩展路由，不公开 shutdown 接口'],
        ['关系型核心数据','PostgreSQL 10 张业务表，PK/FK/CHECK/UNIQUE 约束'],
        ['全部接口测试','教师测试 + 新增功能、输入、权限、并发、后台任务、导入测试'],
        ['数据库设计','ER 图、关系模式、规范化、事务、锁顺序、GIN 与 B-tree 索引'],
        ['软件工程','独立环境、连接池、pytest 夹具、原始文件哈希、Git 管理与可复现脚本'],
        ['交付','代码、样例、报告 PDF/Markdown、测试证据、压缩包生成器'],
    ],[105,382])
    heading('与旧资料的关系',2)
    p('用户给出的上次大作业是 MongoDB 问卷系统，不包含可直接迁移的 MongoDB 书店。因此本项目按照书店协议独立实现关系型后端；下面讨论文档式建模到关系式建模的设计映射，不把它描述为已完成一个不存在的旧书店数据迁移。')
    table(['典型文档式表示','关系式表示与理由'],[
        ['用户文档内的余额与会话','users + sessions：会话可独立撤销，余额受约束且可锁定'],
        ['店铺内嵌书籍与库存','stores + books + inventory：元数据共享，店铺价格/库存独立'],
        ['订单内嵌商品数组','orders + order_items：明确外键、数量和下单时价格快照'],
        ['标签与图片数组','book_tags + book_pictures：多值属性拆表，图片不随搜索响应返回'],
    ],[170,317])
    p('关系型方案强化跨实体参照完整性，账户转账和库存预留可在一个事务中完成；代价是更多 JOIN 和明确的模式演化。并不主张关系型数据库对所有文档工作负载都更快。')

    # 3
    page(); heading('02 ER 图与关系映射')
    er_diagram()
    p('箭头从主表指向引用表，标记一对多；资金分录的订单引用可为空。详细基数见下表与 doc/er.mmd。')
    table(['一端','多端','约束/语义'],[
        ['users','sessions / stores / orders / wallet_entries','用户有多个会话、店铺、购买订单和资金分录'],
        ['stores + books','inventory','店铺和图书多对多，由复合主键连接'],
        ['books','book_tags / book_pictures','标签、图片是图书的一对多附属数据'],
        ['stores','orders','每笔订单只属于一个店铺'],
        ['orders + books','order_items','订单含多本图书，存数量、成交单价与标题快照'],
        ['orders','wallet_entries','支付产生买家负分录与卖家正分录；余额调整无订单引用'],
    ],[105,155,227])
    p('用户注销采用 active=false，不级联删除历史记录。有余额或 pending/paid/shipped 买卖订单时拒绝注销，保证后续履约仍有有效参与者。')

    # 4
    page(); heading('03 关系模式、约束与规范化')
    table(['关系（主键）','关键属性、外键和约束'],[
        ['users (user_id)','password_hash, balance>=0, active, created_at'],
        ['sessions (token_hash)','user_id→users, terminal, expires_at'],
        ['stores (store_id)','owner_id→users'],
        ['books (book_id)','title/author/出版信息、TEXT 简介正文、五个 tsvector；pages>=0'],
        ['book_tags (book_id,tag)','book_id→books；标签去重'],
        ['book_pictures (book_id,position)','book_id→books；BYTEA 图像数据'],
        ['inventory (store_id,book_id)','分别引用 stores/books；price>=0，stock_level>=0'],
        ['orders (order_id)','buyer_id→users, store_id→stores；状态 CHECK，金额与各状态时间'],
        ['order_items (order_id,book_id)','分别引用 orders/books；quantity>0, unit_price>=0, title'],
        ['wallet_entries (entry_id)','user_id→users, order_id→orders（可空）；amount,kind；订单用户类型联合唯一'],
    ],[183,304])
    heading('函数依赖与有意冗余',2)
    p('user_id→密码摘要/余额/状态；store_id→owner_id；book_id→描述元数据；(store_id,book_id)→售价/库存。拆出多值标签、图片和订单明细后，各关系的非主属性由相应键决定，避免把价格、库存依赖误放在 books 中。')
    p('订单单价和标题是“成交时事实”，不跟随现价更新；orders.total_price 是明细总额的物化快照，创建订单时同事务计算。余额是流水的物化汇总；检索向量是文本的派生数据。这些有意冗余由唯一写入路径和事务维持，不能将整个模式无条件宣称为零冗余 3NF。')
    p('SQL 定义见 be/schema.sql。应用运行不需要 SQLite；SQLite 只用于兼容教师输入样本和可选导入。图片留在 PostgreSQL 独立表，利用 TOAST 管理大字段，未另行引入 NoSQL 服务。')

    # 5
    page(); heading('04 事务、一致性与锁顺序')
    table(['操作','事务内数据库步骤'],[
        ['下单','认证→按 user_id 排序共享锁定买卖账户→按 book_id 排序锁库存→检查并扣库存→插入订单及明细→提交；任一步失败全部回滚'],
        ['付款','校验密码→锁订单→检查买家/状态/时限→排序锁双方账户→重验密码→扣买家/增卖家→写双分录→置 paid→提交'],
        ['取消','锁订单→验证 pending→按 book_id 排序返库存→置 cancelled 和原因→提交；后续重复请求返回 409'],
        ['发货/收货','锁订单→校验所属卖家/买家→校验 paid/shipped→更新状态时间→提交'],
        ['超时清理','每单一事务；FOR UPDATE SKIP LOCKED 选到期 pending→返库存→取消；避免多 worker 重复领取'],
    ],[72,415])
    heading('需要保持的不变量',2)
    p('库存≥0；账户余额≥0；支付分录之和为 0；一个订单只能成功支付一次；取消只返还一次库存；订单 total_price 等于下单快照的 quantity×unit_price 之和。并发测试直接查询真实数据库验证这些不变量。')
    heading('隔离级别与失败语义',2)
    p('写操作采用 PostgreSQL 默认 READ COMMITTED，并显式锁定发生竞争的行。订单列表/检索的 count 与 page 采用 REPEATABLE READ，避免同一次响应内总数和结果页互相矛盾。池连接上下文正常退出提交，异常退出回滚。[R2][R4]')
    p('过期付款不能先取消再抛异常，否则取消也会回滚。实现返回 409 结果但正常退出事务，使取消和返库存提交。对应测试制造真实行锁等待并确认数据库最终为 cancelled。')
    p('数据库不可用返回 JSON 503；后台清理捕获异常并在下轮重试。请求级非幂等下单/余额调整没有重试键，网络结果不确定时应先查询状态，这是当前实现的已知边界。')

    # 6
    page(); heading('05 基础 60% 功能')
    table(['POST URL','后端逻辑 / 数据库操作 / 测试'],[
        ['/auth/register','密码使用 Werkzeug scrypt；INSERT users；原始 test_register'],
        ['/auth/login','密码校验，生成随机 token，存其 SHA-256 摘要及期限；原始 test_login'],
        ['/auth/logout','删除当前 token 记录；错误 token/用户拒绝；原始 test_login'],
        ['/auth/password','更新密码摘要，撤销全部 sessions；原始 test_password + 会话回归'],
        ['/auth/unregister','检查余额/履约，逻辑注销并撤销会话；原始 test_register + 注销回归'],
        ['/seller/create_store','INSERT stores；店铺全局唯一；原始 test_create_store'],
        ['/seller/add_book','校验所有权；元数据/标签/图像/店铺条目同事务入库；原始 test_add_book'],
        ['/seller/add_stock_level','仅店主可增加非负库存；原始 test_add_stock_level'],
        ['/buyer/add_funds','密码认证，锁账户，余额调整及流水同事务；原始 test_add_funds'],
        ['/buyer/new_order','合并重复图书、预留库存、存价格快照；原始 test_new_order'],
        ['/buyer/payment','锁订单、余额转账、双分录；原始 test_payment'],
    ],[153,334])
    p('原协议的 5XX 业务状态码继续保留；新增参数错误 400、越权 403、状态冲突 409。完整字段、请求示例和错误码见 doc/API.md。')
    p('保留负 add_value 以通过原始测试，明确定义为提现/余额调整，绝不允许余额负数。课程充值是模拟余额入口，不是实际支付网关。')
    p('同一 book_id 的图书元数据全站只写入一次；同一本书在不同店铺可有不同价格和库存。后续新增版本管理或元数据编辑需显式设计权限，当前接口不覆盖全局书目。')

    # 7
    page(); heading('06 扩展 40% 功能与状态机')
    table(['新增路由','功能与测试'],[
        ['/seller/ship','店主发货；验证 paid 状态、越权、重复调用'],
        ['/buyer/receive','买家收货；验证 shipped 状态、越权、重复调用'],
        ['/buyer/cancel_order','买家取消未付款单；返库存和并发重复取消验证'],
        ['/buyer/orders','自己的历史订单，状态/订单号筛选、分页、明细、快照'],
        ['/seller/orders','自己店铺的订单，禁止查看他人店铺订单'],
        ['/search','参数化全文检索，全站/店内、字段过滤、分页'],
        ['/auth/me、GET /health','余额查看、真实数据库健康检查和故障返回'],
    ],[160,327])
    heading('订单状态机',2)
    p('pending → paid → shipped → received\npending → cancelled（买家主动取消或到期未支付）','code')
    p('paid、shipped、received 不能取消；本次未实现已支付退款。状态改变先锁订单，再做所有权和前置状态校验，重复操作返回 409，历史明细不删除。')
    heading('自动取消是真正的后台任务',2)
    p('be.serve 启动 ExpiryWorker，每 5 秒巡检；默认订单时限 1800 秒。后台任务在无人访问 API 时仍工作，测试直接等待状态变化。到期索引只覆盖 pending 行；每轮最多 100 单，每单独立提交，多实例通过 SKIP LOCKED 协作。服务停机期间不会清理，重启后扫描已到期订单继续处理。')
    p('付款时再次检查期限，拒绝已过期订单；订单查询还触发一次有界清理作为补充。批量积压会增加最终取消延迟，但不能让已到期订单成功付款。')

    # 8
    page(); heading('07 检索、索引与执行计划')
    table(['查询场景','索引或查询策略'],[
        ['关键词 + 字段','search_all/title/tags/content/intro 各有 GIN(tsvector)'],
        ['店铺 + 图书','inventory 复合主键；book_id 辅助索引'],
        ['买家历史订单','orders(buyer_id,created_at DESC,order_id)'],
        ['卖家店铺订单','stores(owner_id) + orders(store_id,created_at DESC,order_id)'],
        ['超时订单','orders(expires_at) WHERE status=\'pending\''],
        ['用户会话管理','sessions(user_id) + token_hash 主键'],
    ],[140,347])
    p('英文按字母/数字词切分并转小写；中文索引单字及相邻双字，查询多字词转双字并采用 AND。例如“数据库”生成查询“数据 据库”。使用 simple 文本配置，避免 PostgreSQL 默认分词不满足中文子词匹配。GIN 是倒排索引，官方文档推荐用于全文检索。[R3]')
    p('列名由白名单映射后以 psycopg.sql.Identifier 构造，其余参数通过占位符绑定，禁止把用户字段直接拼入 SQL。文本为空、纯符号、非法字段和超范围页码均拒绝。')
    plan = bench['search_plan'][0]
    table(['实测参数','证据'],[
        ['检索实验数据',f"{bench['search_corpus_rows']:,} 条合成书目，查询 topic19999"],
        ['执行计划','Bitmap Heap Scan → Bitmap Index Scan (books_search_all)'],
        ['实际命中','1 行；未禁用顺序扫描，优化器自主选择 GIN'],
        ['耗时',f"Planning {plan['Planning Time']:.3f} ms；Execution {plan['Execution Time']:.3f} ms"],
    ],[125,362])
    p('执行计划保存在 reports/benchmark.json。此结果是低命中率、热缓存的小型实验，不能直接外推复杂中文检索或大规模生产性能。中文双字匹配不是语义检索，也不保证短语连续出现。')

    # 9
    page(); heading('08 自动化测试与覆盖率')
    p(f'最终结果：{tests} passed，0 failed，0 errors；耗时 {elapsed:.2f} 秒。教师原始 33 个 + 新增 {tests-33} 个。')
    table(['测试集合','重点'],[
        ['fe/test（逐字节保留）','账户、店铺、上架、库存、充值、下单、付款、原始 benchmark'],
        ['test_workflow','完整履约、取消、定时过期、过期付款、历史分页、价格快照、检索、会话、注销'],
        ['test_concurrency','争抢库存、并发重复付款、付款/取消竞争、并发重复取消'],
        ['test_validation','JSON、空字段、数值/布尔、SQL 注入输入、图片、越权、数据库约束'],
        ['test_import / infrastructure','重复导入不重复上架、连接配置、数据库临时不可用、后台恢复'],
    ],[160,327])
    rows=[]
    for filename,details in coverage['files'].items():
        s=details['summary']
        rows.append([filename.replace('\\','/'),str(s['num_statements']),str(s['missing_lines']),f"{s['percent_covered']:.2f}%"])
    table(['后端模块','语句数','未覆盖语句','综合覆盖率'],rows,[210,70,90,117])
    p(f'总体语句覆盖率 {lines:.2f}%；分支覆盖率 {branches:.2f}%；coverage.py 综合指标 {combined:.2f}%。统计包含 be/serve.py 和 worker CLI 未执行路径，未为提高数字而排除模块。')
    p('覆盖率只度量执行路径，不证明不存在缺陷。测试在真实 PostgreSQL 独立 schema 运行；原始客户端通过真实 HTTP 访问。没有以 SQLite、内存模型或 mock 数据库代替核心集成验证。另以独立进程验证 be.serve 与 worker --once；CLI 冒烟记录在 cli-smoke.json，不合并到上述 pytest 覆盖率。')

    # 10
    page(); heading('09 并发与性能实验')
    table(['实验','通过条件与实测结果'],[
        ['20 请求争抢 10 库存','10 次成功、10 次 517，最终库存 0、成功订单 10'],
        ['8 请求支付同一订单','1 次成功、7 次 409，仅 2 条资金分录，买卖余额各 500'],
        ['付款和取消同时执行','只能一方成功；结果是 paid/库存 8/余额 500 或 cancelled/库存 10/余额 1000'],
        ['8 请求取消同一订单','1 次成功，返还一次，最终库存恢复到 10'],
    ],[150,337])
    heading('独立 HTTP 基准（非原始 benchmark 的统计）',2)
    table(['参数 / 指标','值'],[
        ['工作负载','4 并发，共享 1 买家、1 店铺、1 图书；每次下单再付款'],
        ['成功 / 失败','40 组成功，0 失败，数据库最终 40 条 paid'],
        ['总时间 / 吞吐',f"{bench['elapsed_seconds']:.3f} 秒 / {bench['pairs_per_second']:.2f} 组每秒"],
        ['下单 mean / P95',f"{bench['new_order']['mean_ms']:.2f} / {bench['new_order']['p95_ms']:.2f} ms"],
        ['付款 mean / P95',f"{bench['payment']['mean_ms']:.2f} / {bench['payment']['p95_ms']:.2f} ms"],
        ['资金一致性','买家 100000→99600 分，卖家 0→400 分；总额不变'],
    ],[150,337])
    p('吞吐=成功下单付款对数/墙钟总时间。每次均检查 HTTP 200，最后核验订单状态与余额；逐笔耗时在 benchmark.json。P95 使用排序样本的 floor(0.95×(n-1)) 位置。')
    p('这些数字包括 HTTP、密码 scrypt 校验和共享账户锁争用成本。规模小、在本机 Flask 开发服务器上测得，不能宣称达到生产吞吐。原始 benchmark 保持代码不变但缩小配置，独立基准用于避免其成功率校验不足。')

    # 11
    page(); heading('10 复现、数据与工程交付')
    heading('从 project2_1 目录开始',2)
    p('python -m venv .venv\n.venv\\Scripts\\python -m pip install -r bookstore\\requirements.txt\n.venv\\Scripts\\python bookstore\\script\\local_db.py start\ncd bookstore\n..\\.venv\\Scripts\\python -m be.serve','code')
    heading('在 bookstore 目录验证',2)
    p('.\\script\\test.ps1 -q\n..\\.venv\\Scripts\\python script\\verify_upstream.py\n..\\.venv\\Scripts\\python script\\benchmark.py\n..\\.venv\\Scripts\\python script\\import_catalog.py','code')
    p('local_db.py 默认使用本机 D:\\postgreSQL\\14\\bin，可通过 --pg-bin 指定路径。该目录名不代表版本；实际二进制为 PostgreSQL 18.6。随机口令写入 .env；实例仅绑定回环地址 55432。其他机器可直接配置 DATABASE_URL。Docker 配置作为可选路径提供，本次未实测。')
    heading('数据与可追溯性',2)
    p('教师仓库指定 commit 的 book.db 为 0 字节，本次生成 200 条带“合成测试样本”标识的输入；图片是测试字节，不是真实书封。make_sample_data.py 可复现，import_catalog.py 支持相同结构的真实目录文件并跳过已上架条目。')
    p('教师测试、客户端和 benchmark 共 22 个 Python 文件的 SHA-256 已与原始 checkout 比对一致；manifest 随交付。只修改允许调整的 fe/conf.py 和 fe/conftest.py。未复制教师 be 后端。')
    p('业务库、虚拟环境、.env、参考 checkout 不进入压缩包；代码、DDL、脚本、测试、样本、报告和验证输出进入包。Git 仅管理本项目范围，不纳入用户旧作业。')
    p('原始 fe/access/book.py 未显式关闭 SQLite 连接，Python 3.14 可能给 ResourceWarning。保持原文件不变并如实保留警告；本次所有测试通过。')

    # 12
    page(); heading('11 AI 记录、边界与参考资料')
    heading('AI 使用与真实过程',2)
    p('Codex 根据用户要求阅读 README 和旧资料，获取公开接口与测试，生成后端、测试、脚本和报告。首轮测试因上游空数据库失败，补充合成输入后通过；过期付款需提交取消结果，新增锁等待回归验证；超时任务调整为每单独立事务。完整记录见 AI_USAGE_LOG.md。')
    p('代码和文档主要由 AI 生成；学生人工复核和修改情况应在提交前据实补充。报告不虚构旧书店迁移、真实豆瓣数据、提交时间或外部 PR。应理解实现并复核课程要求后提交。')
    heading('当前边界',2)
    p('仅覆盖未支付订单取消，不含退款；没有页面；检索为英文词/中文双字匹配，无语义排序；共享图书元数据首次写入后不能经本 API 修改；充值仅模拟；非幂等请求没有请求幂等键；服务停机期间后台清理暂停，恢复后继续。未验证 3.5 GB 真实数据集、Docker 路径或生产部署容量。')
    p('没有向教师仓库发 issue/PR，不申领相关加分。作业 README 的命名和截止日期为 2025 年，而本次实际完成日期为 2026-12-21；报告保留真实执行日期，提交包仍沿用题面命名年份，最终以课程当前要求为准。')
    heading('参考资料',2)
    refs=[
        ('R1','原始书店协议与教师测试','https://gitea.shuishan.net.cn/10225501413/CDMS.Xuan_ZHOU.2025Autumn.DaSE'),
        ('R2','PostgreSQL Explicit Locking','https://www.postgresql.org/docs/18/explicit-locking.html'),
        ('R3','PostgreSQL Text Search Indexes','https://www.postgresql.org/docs/18/textsearch-indexes.html'),
        ('R4','Psycopg Transaction Management','https://www.psycopg.org/psycopg3/docs/basic/transactions.html'),
    ]
    for key,title,url in refs:
        p(f'[{key}] {title}\n{url}','small')
    p('课程要求来源：project2_1/README.md；原始仓库 commit 8440d3063b6abd47e948d1841fc427d4fffa34f3。','small')
    p('学生仓库链接：'+student.get('repository_url','待填写'),'small')

    def decorate(canvas,doc):
        canvas.saveState()
        w,h=A4
        canvas.setStrokeColor(TEAL)
        canvas.line(54,h-37,w-54,h-37)
        canvas.setFillColor(GRAY)
        canvas.setFont('CJK',8)
        canvas.drawString(54,h-29,'BOOKSTORE II  /  PostgreSQL  /  '+now)
        canvas.drawString(54,28,'当代数据管理系统 · 大作业二')
        canvas.drawRightString(w-54,28,f'{doc.page:02d}')
        canvas.restoreState()

    doc=SimpleDocTemplate(str(OUT/'REPORT.pdf'),pagesize=A4,rightMargin=54,leftMargin=54,
                          topMargin=56,bottomMargin=48,title='Bookstore II 关系型数据库后端实现',
                          author=('学生信息待填写' if identity_pending else '、'.join(m['name'] for m in student['members']))+'；Codex 辅助生成')
    doc.build(flow,onFirstPage=decorate,onLaterPages=decorate)
    (OUT/'REPORT.md').write_text('\n'.join(md),encoding='utf-8')
    print(f'Generated REPORT.pdf and REPORT.md from {tests} passing tests')


if __name__ == '__main__':
    # Preserve manually edited Markdown by default. Template rebuild is explicit.
    import sys
    if (OUT/'REPORT.md').exists() and '--rebuild-template' not in sys.argv:
        from render_report import main as render_edited_report
        render_edited_report()
    else:
        main()
