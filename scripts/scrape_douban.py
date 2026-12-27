"""Fetch public Douban subject pages and extract public work metadata only.
Use only for a small class demo; honor Douban terms, robots policy and rate limits.
"""
import argparse, json, re, time
from pathlib import Path
import requests
from bs4 import BeautifulSoup

def scrape_one(url):
    m=re.search(r"subject/(\d+)",url)
    if not m: raise ValueError(f"not a Douban subject URL: {url}")
    headers={"User-Agent":"Mozilla/5.0 (compatible; StudentCourseProject/1.0; +local demo)"}
    response=requests.get(url,headers=headers,timeout=20)
    response.raise_for_status()
    return parse_subject(response.content,url)

def parse_subject(html,url):
    m=re.search(r"subject/(\d+)",url)
    soup=BeautifulSoup(html,"html.parser")
    if not soup.select_one("h1") or not soup.select_one("#info"):
        raise ValueError("Not a public subject page")
    title=(soup.select_one("h1 span") or soup.h1).get_text(" ",strip=True)
    info=soup.select_one("#info")
    category="movie" if "movie.douban.com" in url else "book" if "book.douban.com" in url else "tv"
    creator=""
    date=None
    if info:
        lines=[x.strip() for x in info.get_text("\n",strip=True).splitlines() if x.strip()]
        creator=" / ".join(x for x in lines if any(k in x for k in ("导演","作者","编剧")))
        for x in lines:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}",x): date=x; break
    names=[n.get_text(strip=True) for n in info.select('[rel="v:directedBy"], a[href*="/author/"]')]
    if names: creator=" / ".join(dict.fromkeys(names))
    match=re.search(r"\d{4}-\d{2}-\d{2}", info.get_text(" "))
    if match: date=match.group()
    comments=list(dict.fromkeys(n.get_text(" ",strip=True) for n in soup.select(".comment-item .short")))
    summary=soup.select_one("#link-report .all") or soup.select_one("#link-report") or soup.select_one("#content .intro")
    cover=soup.select_one("#mainpic img") or soup.select_one("#mainpic a img")
    rating=soup.select_one("strong[property='v:average']")
    tags=[x.get_text(strip=True) for x in soup.select(".tags-body a, .tag a, [property='v:genre']")]
    return {"douban_id":m.group(1),"title":title,"category":category,"release_date":date,
            "creators":creator,"summary":summary.get_text(" ",strip=True) if summary else "",
            "cover_url":cover.get("src") if cover else None,"source_url":url,
            "source_rating":float(rating.get_text(strip=True)) if rating and rating.get_text(strip=True) else None,
            "tags":list(dict.fromkeys(tags))[:20],"comments":[c for c in comments if 0<len(c)<=500][:3]}

def main():
    ap=argparse.ArgumentParser(description="采集少量豆瓣作品公开元数据")
    ap.add_argument("urls",nargs="+",help="豆瓣 subject URL")
    ap.add_argument("--output",default="scraped_works.json")
    ap.add_argument("--delay",type=float,default=3.0,help="请求间隔秒数")
    args=ap.parse_args(); result=[]
    for i,url in enumerate(args.urls):
        if i: time.sleep(max(args.delay,2.0))
        try:
            result.append(scrape_one(url)); print("OK",url)
        except Exception as e:
            print("FAILED",url,str(e))
            break
    if not result:
        raise SystemExit("No records collected. Existing output retained.")
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    if len(result)!=len(args.urls):
        raise SystemExit(f"Partial collection saved to {out}")
    print(f"saved {len(result)} records to {out}")
if __name__=="__main__":main()
