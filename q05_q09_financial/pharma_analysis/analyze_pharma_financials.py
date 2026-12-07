from html import escape
from datetime import datetime
import numpy as np
import pandas as pd
import analyze_public_financials as f
import analyze_market_cap_ranks as k

start, end = k.START, k.END
close, daily = f.prices()
assert list(close.index[[0, -1]]) == [start, end]
k.BASE = f.DOWNLOADS
snapshots = [k.snapshot(day) for day in (start, end)]
mapping = pd.read_csv(f.HERE / "volume_report_sectors.csv", dtype={"code": str}).set_index("code").sector
main = mapping[mapping.eq("제약")].index
bio = mapping[mapping.eq("생물공학")].index
audit_codes = main.union(bio).union(pd.Index(["028300"]))
all_codes = close.columns.union(audit_codes)
names = pd.Series({code: s["name"] for snapshot in snapshots for code,s in snapshot.items()}, name="종목명", dtype=str)
audit = pd.DataFrame({"종목명":names.reindex(audit_codes), "저장 업종":mapping.reindex(audit_codes)})
audit["분석 범위"] = np.select([audit.index.isin(main), audit.index.isin(bio)], ["제약 본표본","생물공학 비교"], default="별도 점검")
audit["주가 패널 포함"] = audit.index.isin(close.columns)
audit["시작일 KRX 포함"] = audit.index.isin(snapshots[0])
audit["종료일 KRX 포함"] = audit.index.isin(snapshots[1])

fin = {year:f.ratios(f.filings(year),all_codes) for year in (2022,2023,2025)}
annual0, annual1, annual2 = (fin[y] for y in (2022,2023,2025))
ret_start = close.loc["2024-07-01":].index[0]
quoted_return = ((close.loc[end] / close.loc[ret_start]) - 1).mul(100)
shares = []
for day in (start,end):
    rows=k.read(f.DOWNLOADS / ("krx_"+day.replace("-","")+".csv"),["종목코드","상장주식수"])
    shares.append(pd.Series({k.code(r["종목코드"]):pd.to_numeric(r["상장주식수"].replace(",",""),errors="coerce") for r in rows}))
share_ratio = shares[1] / shares[0]
endpoint_screen = share_ratio.between(2/3,1.5)
large_jump = close.pct_change(fill_method=None).abs().gt(.5).any()
price_ok = endpoint_screen & ~large_jump.reindex(endpoint_screen.index, fill_value=False)
delta = (annual1.margin - annual0.margin).where(annual1.margin_scope.eq(annual0.margin_scope))
sample_sets = {"제약":main, "생물공학":bio, "제약+생물공학":main.union(bio), "제약+생물공학+HLB":audit_codes}
def corr(a,b):
    pair=pd.concat([a,b],axis=1).dropna()
    return len(pair), f.spearman(pair.iloc[:,0],pair.iloc[:,1]) if len(pair)>2 else np.nan

q5=[]
for label,codes in sample_sets.items():
    result=quoted_return.where(price_ok).reindex(codes)
    x=annual1.margin.reindex(codes)
    d=delta.reindex(codes)
    paired=pd.concat([x,d,result],axis=1).dropna()
    rho1=corr(paired.iloc[:,0],paired.iloc[:,2])
    rho2=corr(paired.iloc[:,1],paired.iloc[:,2])
    q5.append([label,*rho1,*rho2,paired.iloc[:,0].median(),paired.iloc[:,2].median()])
q5=pd.DataFrame(q5,columns=["범위","수준 비교 종목","이익률 수준 ρ","개선 비교 종목","개선 폭 ρ","이익률 중앙값(%)","주가수익률 중앙값(%)"])

market=daily.mean(axis=1)
shock=market.le(market.quantile(.10))
ordinary=market.abs().lt(market.abs().quantile(.90)) & ~shock
q8=[]
for label,codes in sample_sets.items():
    ds=annual0.debt.reindex(codes)
    columns=daily.columns.intersection(codes)
    vols=[(daily.loc[mask,columns].std()*100).where(daily.loc[mask,columns].count().ge(minimum)) for mask,minimum in [(ordinary,60),(shock,20)]]
    paired=pd.concat([ds,*vols],axis=1).dropna()
    q8.append([label,len(paired),f.spearman(paired.iloc[:,0],paired.iloc[:,1]),f.spearman(paired.iloc[:,0],paired.iloc[:,2]),paired.iloc[:,1].median(),paired.iloc[:,2].median()])
q8=pd.DataFrame(q8,columns=["범위","공통 비교 종목","보통일 ρ","급락일 ρ","보통일 변동성 중앙값(%)","급락일 변동성 중앙값(%)"])

# Use identical accounting scope for book value and ROE. Compare previous year-end book values.
def book(codes, year):
    raw=f.filings(year)
    items=[]
    for c in codes:
        for scope, eq, profit in [("연결","owner_equity","owner_net"),("별도","equity","net")]:
            equity=raw.get((c,scope,eq))
            if equity is not None and equity>0:
                net=raw.get((c,scope,profit), np.nan)
                items.append((c,scope,equity,net/equity*100))
                break
    return pd.DataFrame(items,columns=["code","scope","book","roe"]).set_index("code")
b0,b1=book(audit_codes,2022),book(audit_codes,2025)
caps=[pd.Series({c:s["cap"] for c,s in snapshot.items()}) for snapshot in snapshots]
pbr0=(caps[0]/b0.book).reindex(audit_codes)
pbr1=(caps[1]/b1.book).where(b0.scope.eq(b1.scope)).reindex(audit_codes)
endpoint_ret=(close.loc[end]/close.loc[start]-1).mul(100).where(price_ok)
audit["시작 PBR 대용치"]=pbr0
audit["종료 PBR 대용치"]=pbr1.where(price_ok)
audit["시작 ROE 대용치(%)"]=b0.roe
audit["기간 주가수익률(%)"]=endpoint_ret
low_rows=[]
for label,codes in list(sample_sets.items())[:2]:
    a=audit.loc[codes]
    eligible=a["시작 PBR 대용치"].notna().sum()
    low=a[a["시작 PBR 대용치"].between(0,1,inclusive="neither")]
    low_rows.append([label,eligible,len(low),int(low["종료 PBR 대용치"].ge(1).sum()),int(low["종료 PBR 대용치"].lt(1).sum()),int(low["종료 PBR 대용치"].isna().sum())])
q9=pd.DataFrame(low_rows,columns=["범위","시작 산출 종목","1 미만","종료 1 이상","종료 1 미만","종료 미확인"])
low=audit.loc[main].loc[lambda x:x["시작 PBR 대용치"].between(0,1,inclusive="neither")]
roe=low["시작 ROE 대용치(%)"]
q9roe=pd.DataFrame([(label,int(mask.sum()),low.loc[mask,"기간 주가수익률(%)"].count(),low.loc[mask,"기간 주가수익률(%)"].median()) for label,mask in [("양수",roe.gt(0)),("음수",roe.lt(0)),("0 또는 미확인",roe.eq(0)|roe.isna())]],columns=["시작 ROE","종목","수익률 산출","수익률 중앙값(%)"])

pilot = [
    ("068270","셀트리온","2025-02-25","2024년 연간","https://www.celltrion.com/ko-kr/company/media-center/press-release/3757"),
    ("068270","셀트리온","2026-02-05","2025년 연간","https://www.celltrion.com/ko-kr/company/media-center/press-release/4453"),
    ("207940","삼성바이오로직스","2026-01-21","2025년 연간","https://samsungbiologics.com/kr/media/company-news/samsung-biologics-reports-fourth-quarter-and-fiscal-year-2025-financial-results"),
]
pilot.append(("068270","셀트리온","2025-12-31","2025년 4분기 전망","https://www.celltrion.com/ko-kr/company/media-center/press-release/4360"))
event_rows=[]
event_daily=[]
event_sources=[]
for code,name,date,period,source in pilot:
    i=close.index.searchsorted(date)
    stock=daily[code].iloc[i-10:i+11]
    benchmark=market.reindex(stock.index)
    result=(1+stock).cumprod(skipna=False)/(1+benchmark).cumprod(skipna=False)
    result=result.div(result.iloc[9]).sub(1).mul(100)
    event_daily.extend((name,period,date,close.index[i],offset,value) for offset,value in zip(range(-10,11),result))
    event_rows.append([name,period,date,close.index[i],*[result.iloc[10+j] for j in (-10,0,1,5,10)]])
    event_sources.append(f'<a href="{source}">{name} {period}</a>')
q6=pd.DataFrame(event_rows,columns=["종목","실적 기간","공시일","기준 거래일","−10일","당일","+1일","+5일","+10일"])

def table(frame):
    return frame.to_html(index=False,border=0,na_rep="—",float_format=lambda x:f"{x:.2f}")
def line(frame,row,col):
    x=frame.iloc[row][col]
    return "산출 불가" if pd.isna(x) else f"{x:.2f}"

target=f.HERE / "pharma_financial_report"
target.mkdir(exist_ok=True)
pd.DataFrame(event_daily,columns=["종목","실적 기간","공시일","기준 거래일","거래일 오프셋","시장 대비 누적 수익률(%)"]).to_csv(target/"q06_event_daily.csv",index=False,encoding="utf-8-sig")
audit.rename_axis("종목코드").to_csv(target/"sector_code_audit.csv",encoding="utf-8-sig")
for name,data in [("q05_margin",q5),("q06_event_pilot",q6),("q08_debt",q8),("q09_pbr",q9),("q09_roe",q9roe)]:
    data.to_csv(target/(name+".csv"),index=False,encoding="utf-8-sig")
coverage=audit.groupby("분석 범위").agg(매핑=("분석 범위","size"),주가패널=("주가 패널 포함","sum"),시작일KRX=("시작일 KRX 포함","sum"),종료일KRX=("종료일 KRX 포함","sum")).reset_index()
html=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>제약업종 재무제표 연구</title>
<style>body{{font:16px/1.65 system-ui,sans-serif;color:#18243e;background:#f5f6fc;margin:0}}main{{max-width:1050px;margin:auto;padding:26px}}section,header{{background:white;padding:24px;margin:0 0 16px;border-top:3px solid #5367c8;border-radius:6px}}h1,h2{{line-height:1.25;margin:.2em 0 .5em}}a{{color:#354da7}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-size:.88em}}th,td{{padding:.45em .6em;text-align:left;border-bottom:1px solid #dce2ef}}thead{{background:#edf0ff}}small{{color:#485575}}@media print{{body{{background:#fff}}section{{break-inside:avoid}}}}</style>
<main><header><h1>제약업종 재무제표 연구</h1><p>한국 주식시장 · {start}–{end} · 550거래일 주가 패널</p><p>영업이익률, 부채비율, 저PBR은 표본을 산출했다. 실적 발표 반응은 공식 발표 4건을 점검했다. 과거 시장 추정치가 필요한 비교는 자료 확보 범위를 표시했다.</p></header>
<section><h2>종목 범위와 업종 대조</h2><p>저장 업종표는 서버의 네이버 ‘동종업종비교’ HTML에서 추출한 분류다. 이 표에서 ‘제약’을 본표본으로 고정하고 ‘생물공학’을 비교군으로 뒀다. 업종표·KRX 기준일 스냅샷·주가 패널·OpenDART는 6자리 종목코드로 연결했다. 이 분류는 과거 각 날짜의 업종 이력을 뜻하지 않는다.</p>
<div class="scroll">{table(coverage)}</div><p>유한양행·셀트리온·삼성바이오로직스는 저장 표에서 제약, 알테오젠은 생물공학이다. 간암 치료제를 개발하는 HLB(028300)는 저장 표에서 건강관리장비와용품이어서 별도 민감도 비교에 넣었다. 네이버 현재 전체 종목 목록과의 전수 대조는 미확인이다.</p><p><a href="sector_code_audit.csv">종목코드 대조표 다운로드</a> · <a href="https://stock.naver.com/market/stock/kr/industry">네이버 업종</a> · <a href="https://kind.krx.co.kr/external/dst/irReference/18692/%5BHLB%5D%2026%EB%85%84%206%EC%9B%94%20IR%20%EC%9E%90%EB%A3%8C%20%28%EA%B5%AD%EB%AC%B8%29.pdf#page=13">HLB IR</a></p></section>
<section><h2>1. 영업이익률이 높은 종목의 수익률도 높았나?</h2><p>제약 종목 중 두 지표를 모두 비교할 수 있는 {q5.iloc[0,1]}개에서, 이후 수익률과의 순위 상관은 이익률 수준 {line(q5,0,"이익률 수준 ρ")}, 개선 폭 {line(q5,0,"개선 폭 ρ")}였다. 제약과 생물공학의 중앙값은 아래 표에서 비교했다. 두 업종만으로 업종 간 일반적인 관계를 추정하기는 어렵다.</p><div class="scroll">{table(q5)}</div><p><small>2023년 영업이익률 = 영업이익 ÷ 매출. 개선 폭은 동일 재무 범위의 2023년−2022년 이익률 차이. 수익률은 {ret_start} 종가부터 종료일 종가까지 계산했다. KRX 상장주식 수가 2/3~1.5배 범위를 벗어나거나 패널에서 하루 종가가 50% 초과 변한 종목을 제외했다. 배당·기업행사는 완전히 조정되지 않았다.</small></p></section>
<section><h2>2. 실적 발표 뒤 주가는 며칠 만에 반응을 끝내나?</h2><p>셀트리온과 삼성바이오로직스의 공식 실적·전망 발표 4건에서, 발표 직전 거래일 종가 기준 시장 대비 누적 수익률을 계산했다. 아래는 발표 전 10거래일부터 후 10거래일까지의 주요 시점이다. 4건으로 제약업종의 반응 종료일을 정하기 어렵고, 발표 시각과 동일 분기 발표 전 시장 추정치가 확인돼야 예상 상회·하회 비교를 할 수 있다.</p><div class="scroll">{table(q6)}</div><p><small>시장 기준은 주가 패널의 유효 종목 동일비중 일수익률. 누적 주가 배율을 누적 시장 배율로 나눴다. 기업 공식 발표일을 기준으로 하며 휴장일 발표는 다음 거래일로 배정했다. 장 마감 후 공시는 다음 거래일이 첫 반응일일 수 있다. <a href="q06_event_daily.csv">전후 21거래일 결과</a>. {' · '.join(event_sources)}</small></p></section>
<section><h2>3. 제약업종의 영업이익 추정치는 얼마나 빗나갔나?</h2><p><strong>오차 분포와 업종 순위 산출 보류.</strong> OpenDART에는 공시 실적이 있다. 이 분석에 사용할 수 있는 제약 종목별 발표 전 시장 컨센서스 원본 시계열은 확보되지 않았다. 기존 추출 점검에서는 셀트리온의 2024년 4분기 추정 표시가 2024.11.29에 2,736, 2025.03.17에 2,425로 기록됐다. 뒤 관측은 2025.02.25 실적 발표 이후여서 발표 전 예측 비교에서 빼야 한다. 이 두 점으로 발표 전 수정 방향을 판단할 수 없다.</p><p><strong>검증 사례 · 셀트리온 2025년 4분기.</strong> 회사가 2025.12.31 공개한 연결 영업이익 전망은 4,722억 원이었다. DS투자증권의 사후 리뷰에 인용된 당시 시장 예상치 3,968억 원보다 754억 원(+19.0%) 높았다. 2026.02.05 확정치는 4,752억 원으로 회사 전망보다 30억 원 높았다. 첫 공개 전에 인용된 예상치의 관측 날짜는 리뷰에 명시되지 않아 월별 수정 경로에는 쓰지 않았다. <a href="https://www.celltrion.com/ko-kr/company/media-center/press-release/4360">회사 전망</a> · <a href="https://stock.pstatic.net/stock-research/company/66/20260105_company_266937000.pdf#page=2">DS투자증권 리뷰</a> · <a href="https://www.celltrion.com/ko-kr/company/media-center/press-release/4453">확정 실적</a></p><p>종목코드·회계분기·연결/별도·단위를 맞춘 뒤 첫 실적 공개 이전 마지막 컨센서스를 사용한다. 오차는 실제 영업이익 − 마지막 추정치로 계산하고, 30·60·90일 전 값은 해당 시점 이전의 가장 가까운 관측을 사용한다. 오차 중앙값, 절대오차, 과대·과소 추정 비율을 함께 비교한다.</p></section>
<section><h2>4. 부채비율이 높은 종목이 더 크게 흔들렸나?</h2><p>제약 본표본 {q8.iloc[0,1]}개에서 부채비율과 변동성의 순위 상관은 보통일 {line(q8,0,"보통일 ρ")}, 급락일 {line(q8,0,"급락일 ρ")}였다. 이 값은 제약 종목 사이의 비교다. 같은 종목이 두 구간의 비교에 들어가도록 했다.</p><div class="scroll">{table(q8)}</div><p><small>2022년 말 총부채 ÷ 양의 자기자본. 변동성은 구간 내 일수익률 표준편차. 시장 일수익률 하위 10%인 {int(shock.sum())}일을 급락일로, 시장 절대수익률 상위 10%와 급락일을 제외한 {int(ordinary.sum())}일을 보통일로 잡았다. 최소 관측 수는 각각 20일과 60일이다.</small></p></section>
<section><h2>5. PBR 1 미만 종목은 2년 반 뒤 어떻게 됐나?</h2><p>제약과 생물공학에서 시작 시점 1 미만 종목 수와 종료 시점 상태를 비교했다. 두 번째 표는 제약의 저PBR 종목을 시작 ROE 부호로 나눈 결과다.</p><div class="scroll">{table(q9)}{table(q9roe)}</div><p><small>PBR 대용치 = KRX 시가총액 ÷ 장부자본. 시작일은 당시 공개가 확실한 2022년 말 자본, 종료일은 2025년 말 자본을 사용했다. 연결은 지배주주 자본, 별도는 자기자본을 적용했다. 종료 비교는 회계 범위가 같고 주가·주식 수 점검을 통과한 경우만 표시했다. ROE는 2022년 순이익 ÷ 기말자본으로 구한 대용치다. 수익률은 주가 패널 양 끝 종가 기준이다.</small></p></section>
<section><h2>자료와 해석 범위</h2><p>재무 수치는 OpenDART 일괄 다운로드의 표준 계정에서 가져왔다. 12월 결산·원화 기준이며, 계정값이 충돌하거나 자료가 없으면 해당 계산에서 제외했다. 주가 표본에는 상장·상장폐지 및 업종 변경에 따른 표본 편향이 있을 수 있다. 순위 상관은 관찰된 관계를 요약한다.</p><p><a href="https://opendart.fss.or.kr/disclosureinfo/fnltt/dwld/main.do">OpenDART 재무정보 일괄 다운로드</a> · <a href="https://data.krx.co.kr/">KRX 정보데이터시스템</a></p></section></main></html>'''
(target/"pharma_financial_report.html").write_text(html,encoding="utf-8")
print(coverage.to_string(index=False))
for frame in (q5,q6,q8,q9,q9roe):
    print(frame.to_string(index=False))