import csv,re,time
from urllib.parse import urlencode
from urllib.request import urlopen,Request
from html import unescape
from concurrent.futures import ThreadPoolExecutor
host="https://kind.krx.co.kr"
def fetch(path, data=None):
    url = path if path.startswith("https://") else host+path
    for attempt in range(2):
        try:
            with urlopen(Request(url,data=urlencode(data).encode() if data else None),timeout=12) as r:
                return r.read().decode(r.headers.get_content_charset() or "utf-8","replace")
        except Exception:
            if attempt: raise
            time.sleep(.5)
def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]*>"," ",s)).split())
def company(row):
    code=row["종목코드"]; result=[]
    for page in range(1,15):
        html=fetch("/disclosure/details.do",dict(method="searchDetailsSub",currentPage=page,currentPageSize=100,
        orderMode=1,orderStat="D",forward="details_sub",searchCodeType="char",repIsuSrtCd="A"+code,
        searchCorpName=row["종목명"],fromDate="2024-03-01",toDate="2026-09-30"))
        matches=list(re.finditer(r"openDisclsViewer\('(\d+)'[^>]*title='([^']*)'",html))
        for m in matches:
            title=unescape(m[2])
            if re.search(r"잠정.*실적|손익구조|(?:분기|반기|사업)보고서|수시공시의무관련사항",title) and not re.search(r"^\[|자회사의 주요경영사항|종속회사의 주요경영사항",title):
                rowstart=html.rfind("<tr",0,m.start())
                line=html[rowstart:html.index("</tr>",m.end())]
                clock=re.search(r"\d{4}-\d\d-\d\d\s+(\d\d:\d\d)",clean(line))
                result.append((code,row["종목명"],m[1],title,clock[1] if clock else ""))
        if len(matches)<100: break
    return result
def document(r):
    code,name,ident,title,clock=r
    viewer=host+"/common/disclsviewer.do?method=search&acptno="+ident
    try:
        h=fetch(viewer)
        m=re.search(r"<option value=['\"](\d+)\|Y",h)
        if not m: raise ValueError("document not found")
        h=fetch("/common/disclsviewer.do?method=searchContents&docNo="+m[1])
        path=re.search(r"parent\.setPath\('[^']*','([^']+)'",h)
        if not path: raise ValueError("body path not found")
        body=fetch(path[1])
        lines=[]
        for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>",body,re.I|re.S):
            cells=[clean(x) for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>",tr,re.I|re.S)]
            if cells and any(re.search(r"당기실적|당해실적|영업이익|영업손실|실적기간|시작일|종료일|당기 .*분기",c) for c in cells):
                lines.append(" | ".join(cells))
        return (*r,path[1],"\n".join(lines[:18]),"")
    except Exception as err:
        return (*r,viewer,"",str(err))
with open("pharma20_universe.csv",encoding="utf-8-sig",newline="") as f:
    companies=list(csv.DictReader(f))
with ThreadPoolExecutor(max_workers=4) as pool:
    listings=[r for records in pool.map(company,companies) for r in records]
print("KIND listings:",len(listings),flush=True)
with open("q2_kind_evidence.csv","w",encoding="utf-8-sig",newline="") as f:
    writer=csv.writer(f)
    writer.writerow(["code","name","id","title","time","url","body","error"])
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(document,[r for r in listings if "보고서" not in r[3]]):
            writer.writerow(result)
    for r in listings:
        if "보고서" in r[3]:
            writer.writerow((*r,host+"/common/disclsviewer.do?method=search&acptno="+r[2],"",""))