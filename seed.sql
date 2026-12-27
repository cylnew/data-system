UPDATE works SET douban_id='1294639',source_url='https://movie.douban.com/subject/1294639/' WHERE title='勇敢的心' AND douban_id='1292720';
UPDATE works SET douban_id='1292720',source_url='https://movie.douban.com/subject/1292720/' WHERE title='阿甘正传' AND douban_id='1292063';
-- Prototype metadata for demonstration. Ratings and comments are not represented as scraped data.
INSERT INTO works(douban_id,title,category,release_date,creators,summary,source_url) VALUES
('1292052','肖申克的救赎','movie','1994-09-10','弗兰克·德拉邦特','银行家安迪被冤入狱后，在肖申克监狱中守护希望，并逐步改变周围人的生活。','https://movie.douban.com/subject/1292052/'),
('1292720','阿甘正传','movie','1994-06-23','罗伯特·泽米吉斯','阿甘以真诚和坚韧经历人生与时代变迁，也见证亲情、友情与爱情。','https://movie.douban.com/subject/1292720/'),
('1291546','霸王别姬','movie','1993-01-01','陈凯歌','两位京剧演员跨越半个世纪的命运，与舞台内外的时代变迁交织在一起。','https://movie.douban.com/subject/1291546/'),
('1294639','勇敢的心','movie','1995-05-24','梅尔·吉布森','苏格兰战士威廉·华莱士为自由而战的历史题材故事。','https://movie.douban.com/subject/1294639/'),
('1291561','千与千寻','movie','2001-07-20','宫崎骏','少女千寻误入神灵世界，在陌生环境中工作、成长并寻找回家的路。','https://movie.douban.com/subject/1291561/'),
('1295644','这个杀手不太冷','movie','1994-09-14','吕克·贝松','职业杀手里昂与邻居女孩玛蒂尔达在意外相遇后建立特别的情谊。','https://movie.douban.com/subject/1295644/'),
('1292220','情书','movie','1995-03-25','岩井俊二','一封寄往旧地址的信，唤起关于青春、记忆与告别的往事。','https://movie.douban.com/subject/1292220/'),
('1292215','天使爱美丽','movie','2001-04-25','让-皮埃尔·热内','巴黎咖啡馆女侍艾米莉用细小善意改变身边人的生活，也开始面对自己的感情。','https://movie.douban.com/subject/1292215/')
ON CONFLICT(douban_id) DO NOTHING;
INSERT INTO tags(name) VALUES('剧情'),('励志'),('经典'),('动画'),('爱情'),('奇幻'),('冒险') ON CONFLICT DO NOTHING;
INSERT INTO work_tags(work_id,tag_id)
SELECT w.id,t.id FROM (VALUES
('1292052','剧情'),('1292052','励志'),('1292052','经典'),('1292720','剧情'),('1292720','励志'),('1292720','经典'),
('1291546','剧情'),('1291546','爱情'),('1291546','经典'),('1294639','剧情'),('1294639','冒险'),('1294639','经典'),
('1291561','动画'),('1291561','奇幻'),('1291561','冒险'),('1295644','剧情'),('1295644','爱情'),('1295644','经典'),
('1292220','爱情'),('1292220','剧情'),('1292215','爱情'),('1292215','奇幻')
) AS x(douban_id,tag_name) JOIN works w ON w.douban_id=x.douban_id JOIN tags t ON t.name=x.tag_name
ON CONFLICT DO NOTHING;

-- Synthetic local demonstration accounts/reviews; not Douban user content.
INSERT INTO users(username,password_hash,nickname) VALUES
('demo','pbkdf2_sha256$310000$1292052aabbccdde0000112233445566$6363f980a9161b174625bda97868edf0f2bf0af1a493288157c1114d41b938c1','豆瓣体验员'),
('demo2','pbkdf2_sha256$310000$1292063aabbccdde0000112233445566$8f375b2df3d0260829e0d898acac75acc93d44da91e4bcc81cc30af38ef2dee7','影迷小周')
ON CONFLICT(username) DO NOTHING;
INSERT INTO reviews(user_id,work_id,rating,content)
SELECT u.id,w.id,x.rating,x.content FROM (VALUES
('demo','1292052',5,'希望是好事，也许是最好的事。'),
('demo2','1292052',4,'叙事扎实，人物成长令人难忘。'),
('demo','1292720',5,'用平实的视角串起一段人生旅程。'),
('demo2','1292720',4,'温暖而克制，适合反复回味。'),
('demo','1291561',5,'想象力丰富，成长主题很动人。'),
('demo2','1291546',5,'表演和时代叙事都很有力量。')
) AS x(username,douban_id,rating,content)
JOIN users u ON u.username=x.username JOIN works w ON w.douban_id=x.douban_id
ON CONFLICT(user_id,work_id) DO NOTHING;

-- Snapshot from top250.json for offline initialization
WITH films AS (SELECT * FROM jsonb_to_recordset($movies$[
  {
    "title": "肖申克的救赎",
    "douban_id": "1292052",
    "creators": "弗兰克·德拉邦特",
    "release_date": "1994-09-10",
    "summary": "银行家安迪被冤入狱后，在肖申克监狱中守护希望，并逐步改变周围人的生活。",
    "source_url": "https://movie.douban.com/subject/1292052/",
    "tags": [
      "犯罪",
      "经典",
      "剧情",
      "励志"
    ],
    "quote": "希望让人自由。",
    "source_rating": 9.7,
    "comment_ids": [
      32514679,
      233959689,
      3728484
    ],
    "comments": [
      "恐惧让你沦为囚犯，希望让你重获自由。——《肖申克的救赎》",
      "策划了19年的私奔……",
      "关于希望最强有力的注释。"
    ],
    "comments_url": "https://movie.douban.com/subject/1292052/comments/",
    "collected": "2026-12-27"
  },
  {
    "title": "阿甘正传",
    "douban_id": "1292720",
    "creators": "罗伯特·泽米吉斯",
    "release_date": "1994-06-23",
    "summary": "阿甘以真诚和坚韧经历人生与时代变迁，也见证亲情、友情与爱情。",
    "source_url": "https://movie.douban.com/subject/1292720/",
    "tags": [
      "爱情",
      "经典",
      "剧情",
      "励志"
    ],
    "quote": "一部美国近现代史。",
    "source_rating": 9.5,
    "comment_ids": [
      85100454,
      53981583,
      142006
    ],
    "comments": [
      "太甜美的美國夢",
      "羡慕珍妮，不管她多么叛逆、落魄、堕落，永远有阿甘在等她回来",
      "妈妈说，生活就像一盒巧克力……请不要再续下一句，耳朵听的起了茧子。"
    ],
    "comments_url": "https://movie.douban.com/subject/1292720/",
    "collected": "2026-12-27"
  },
  {
    "title": "霸王别姬",
    "douban_id": "1291546",
    "creators": "陈凯歌",
    "release_date": "1993-01-01",
    "summary": "两位京剧演员跨越半个世纪的命运，与舞台内外的时代变迁交织在一起。",
    "source_url": "https://movie.douban.com/subject/1291546/",
    "tags": [
      "爱情",
      "经典",
      "剧情",
      "同性"
    ],
    "quote": "风华绝代。",
    "source_rating": 9.6,
    "comment_ids": [
      7673347,
      14839447,
      2049928
    ],
    "comments": [
      "风华绝代",
      "请再给我一个昏暗场地和一个下午",
      "不解,拍出过霸王别姬的人怎能拍出无极来"
    ],
    "comments_url": "https://movie.douban.com/subject/1291546/",
    "collected": "2026-12-27"
  },
  {
    "title": "勇敢的心",
    "douban_id": "1294639",
    "creators": "梅尔·吉布森",
    "release_date": "1995-05-24",
    "summary": "苏格兰战士威廉·华莱士为自由而战的历史题材故事。",
    "source_url": "https://movie.douban.com/subject/1294639/",
    "tags": [
      "经典",
      "剧情",
      "冒险"
    ],
    "source_rating": 8.9,
    "comment_ids": [
      36691143,
      28429645,
      1050580
    ],
    "comments": [
      "其实觉得一般来着",
      "有时候男人的一句嘶吼也可以让人流泪",
      "一句“freedom”煽的我眼泪哗哗的"
    ],
    "comments_url": "https://movie.douban.com/subject/1294639/",
    "collected": "2026-12-27"
  },
  {
    "title": "千与千寻",
    "douban_id": "1291561",
    "creators": "宫崎骏",
    "release_date": "2001-07-20",
    "summary": "少女千寻误入神灵世界，在陌生环境中工作、成长并寻找回家的路。",
    "source_url": "https://movie.douban.com/subject/1291561/",
    "tags": [
      "动画",
      "剧情",
      "冒险",
      "奇幻"
    ],
    "quote": "最好的宫崎骏，最好的久石让。",
    "source_rating": 9.4,
    "comment_ids": [
      6219240,
      192187165,
      9512114
    ],
    "comments": [
      "不努力工作会变成猪",
      "最好的宫崎骏，最好的久石让。",
      "十年后重看只想大哭，其实我们都明白这个结局。"
    ],
    "comments_url": "https://movie.douban.com/subject/1291561/",
    "collected": "2026-12-27"
  },
  {
    "title": "这个杀手不太冷",
    "douban_id": "1295644",
    "creators": "吕克·贝松",
    "release_date": "1994-09-14",
    "summary": "职业杀手里昂与邻居女孩玛蒂尔达在意外相遇后建立特别的情谊。",
    "source_url": "https://movie.douban.com/subject/1295644/",
    "tags": [
      "爱情",
      "动作",
      "犯罪",
      "经典",
      "剧情"
    ],
    "quote": "怪蜀黍和小萝莉不得不说的故事。",
    "source_rating": 9.4,
    "comment_ids": [
      487127366,
      6557336,
      18736491
    ],
    "comments": [
      "我没啥感觉的公认好片。",
      "我开始想要过得快乐，睡在床上，有牵挂",
      "一半的魅力来自反派：Gary Oldman."
    ],
    "comments_url": "https://movie.douban.com/subject/1295644/",
    "collected": "2026-12-27"
  },
  {
    "title": "情书",
    "douban_id": "1292220",
    "creators": "岩井俊二",
    "release_date": "1995-03-25",
    "summary": "一封寄往旧地址的信，唤起关于青春、记忆与告别的往事。",
    "source_url": "https://movie.douban.com/subject/1292220/",
    "tags": [
      "爱情",
      "剧情"
    ],
    "source_rating": 8.9,
    "comment_ids": [
      17050442,
      31317952,
      7359627
    ],
    "comments": [
      "暗恋的极致",
      "总是点到为止的岩井俊二.",
      "不喜欢这部电影,看得我要睡着了"
    ],
    "comments_url": "https://movie.douban.com/subject/1292220/",
    "collected": "2026-12-27"
  },
  {
    "title": "天使爱美丽",
    "douban_id": "1292215",
    "creators": "让-皮埃尔·热内",
    "release_date": "2001-04-25",
    "summary": "巴黎咖啡馆女侍艾米莉用细小善意改变身边人的生活，也开始面对自己的感情。",
    "source_url": "https://movie.douban.com/subject/1292215/",
    "tags": [
      "爱情",
      "奇幻"
    ],
    "source_rating": 8.7,
    "comment_ids": [
      4382349,
      560216894,
      5105
    ],
    "comments": [
      "左上唇，右脸颊，左眼，右后脖颈。",
      "没有你，良辰美景奈何？法国式的温馨神秘，爱死了的爱情",
      "艾米丽扶着那个盲老头走过马路和天桥和无数商店，飞快地告诉他自己看到了什么，然后又像天使一样离开。"
    ],
    "comments_url": "https://movie.douban.com/subject/1292215/",
    "collected": "2026-12-27"
  }
]
$movies$::jsonb)
 AS x(douban_id text,source_rating numeric,quote text,comments jsonb,tags jsonb)),
updated AS (
 UPDATE works w SET source_rating=f.source_rating,source_quote=f.quote
 FROM films f WHERE w.douban_id=f.douban_id RETURNING w.id,w.douban_id
), inserted AS (
 INSERT INTO tags(name) SELECT DISTINCT jsonb_array_elements_text(tags) FROM films
 ON CONFLICT(name) DO UPDATE SET name=excluded.name RETURNING id,name
), attached AS (
 INSERT INTO work_tags(work_id,tag_id)
 SELECT w.id,t.id FROM updated w JOIN films f USING(douban_id) JOIN inserted t ON f.tags ? t.name
 ON CONFLICT DO NOTHING
)
INSERT INTO source_comments(work_id,content)
 SELECT w.id,jsonb_array_elements_text(f.comments) FROM updated w JOIN films f USING(douban_id)
 ON CONFLICT DO NOTHING;
