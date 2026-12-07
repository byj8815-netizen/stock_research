import csv, re, sys
from html import unescape
from urllib.request import urlopen
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

def fetch(url):
    with urlopen(url, timeout=12) as r:
        return r.read().decode("utf-8", "replace")

def clean(x):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", x)).split())

def get(row):
    try:
        ident = row["id"]
        page = fetch("https://dart.fss.or.kr/dsaf001/main.do?rcpNo="+ident)
        hit = re.search(r'viewDoc\("' + ident + r'",\s*"(\d+)",\s*"0",\s*"0",\s*"0",\s*"HTML"', page)
        if not hit:
            return {**row,"text":"","error":"viewer parse"}
        body = fetch("https://dart.fss.or.kr/report/viewer.do?"+urlencode(
            dict(rcpNo=ident,dcmNo=hit[1],eleId=0,offset=0,length=0,dtd="HTML")))
        cells = []
        for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>",body,re.I|re.S):
            fields = [clean(x) for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>",tr,re.I|re.S)]
            if fields and any(re.search(r"당기실적|당해실적|제공.예정|영업이익|영업손실|실적기간|시작일|종료일|종료하는",f) for f in fields):
                cells.append(" | ".join(fields))
        return {**row,"text":"\n".join(cells[:25]),"error":"" if cells else "no rows"}
    except Exception as exc:
        return {**row,"text":"","error":str(exc)}

with open("q2_dart_disclosures.csv",encoding="utf-8-sig",newline="") as data:
    rows = [r for r in csv.DictReader(data) if not r["title"].startswith("[") and
            re.search(r"잠정|손익구조|수시공시의무관련사항|영업실적등에대한전망",r["title"])]
with ThreadPoolExecutor(max_workers=5) as pool:
    with open("q2_dart_release_evidence.csv","w",encoding="utf-8-sig",newline="") as output:
        w=csv.DictWriter(output,fieldnames=list(rows[0])+["text","error"])
        w.writeheader()
        for row in pool.map(get,rows):
            w.writerow(row)
print(len(rows))