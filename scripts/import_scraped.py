"""Import cleaned JSON emitted by scrape_douban.py into PostgreSQL."""
import argparse,json,os
from pathlib import Path
import psycopg

def main():
    ap=argparse.ArgumentParser();ap.add_argument("json_file");args=ap.parse_args()
    rows=json.loads(Path(args.json_file).read_text(encoding="utf-8"))
    url=os.getenv("DATABASE_URL","postgresql://douban:douban_dev_password@localhost:5432/douban")
    with psycopg.connect(url) as conn:
        import_rows(conn, rows)
    print(f"imported/updated {len(rows)} work records")


def import_rows(conn, rows):
    if not isinstance(rows,list) or not rows:
        raise ValueError("Expected a non-empty array")
    for x in rows:
        if not str(x['douban_id']).isdigit() or not x['title'].strip():
            raise ValueError("Invalid subject")

        conn.execute("""INSERT INTO works(douban_id,title,category,release_date,creators,summary,cover_url,source_url,source_rating,source_quote)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(douban_id) DO UPDATE SET title=excluded.title,
          category=excluded.category,release_date=COALESCE(excluded.release_date,works.release_date),creators=COALESCE(NULLIF(excluded.creators,''),works.creators),
          summary=COALESCE(NULLIF(excluded.summary,''),works.summary),
          cover_url=COALESCE(excluded.cover_url,works.cover_url),
          source_url=COALESCE(works.source_url,excluded.source_url),
          source_rating=COALESCE(excluded.source_rating,works.source_rating),
          source_quote=COALESCE(excluded.source_quote,works.source_quote)""",
          (x.get("douban_id"),x["title"],x.get("category","movie"),x.get("release_date"),x.get("creators", ""),x.get("summary", ""),x.get("cover_url"),x.get("source_url"),x.get("source_rating"),x.get("quote")))
        work=conn.execute("SELECT id FROM works WHERE douban_id=%s",(x.get("douban_id"),)).fetchone()[0]
        for comment in x.get("comments",[]):
            conn.execute("INSERT INTO source_comments(work_id,content) VALUES(%s,%s) ON CONFLICT DO NOTHING",(work,comment.strip()))
        for name in x.get("tags",[]):
            conn.execute("INSERT INTO tags(name) VALUES(%s) ON CONFLICT(name) DO NOTHING",(name,))
            conn.execute("INSERT INTO work_tags(work_id,tag_id) SELECT %s,id FROM tags WHERE name=%s ON CONFLICT DO NOTHING",(work,name))

if __name__=="__main__":main()
