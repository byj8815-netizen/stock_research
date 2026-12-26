"""Regenerate the report's 17 figures from recalculated and archived statistics."""
import csv
import json
import os
import sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from numpy.lib.stride_tricks import sliding_window_view

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "final"
FIG = ROOT / "figures"
FIG.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT / "code" / "additional_analysis"))
from recalculate import Panel, Inputs
from market import ranks

font = os.environ.get("STOCK_FONT")
if font:
    font_manager.fontManager.addfont(font)
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=font).get_name()
else:
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in ["Malgun Gothic", "Noto Sans CJK KR", "NanumGothic", "AppleGothic"]:
        if name in installed:
            plt.rcParams["font.family"] = name
            break
    else:
        raise SystemExit("Install a Korean font (e.g. fonts-noto-cjk) or set STOCK_FONT.")
plt.rcParams.update({"axes.unicode_minus": False, "font.size": 12,
                     "axes.labelsize": 12, "xtick.labelsize": 12,
                     "ytick.labelsize": 12, "legend.fontsize": 12,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white",
                     "savefig.facecolor": "white", "savefig.transparent": False,
                     "axes.axisbelow": True})
BLUE, TEAL, ORANGE, GRAY = "#2865a8", "#008f83", "#c46b36", "#8795a6"

with (DATA / "figure_values.csv").open(encoding="utf-8-sig", newline="") as f:
    saved = list(csv.DictReader(f))
result = json.loads((OUT / "recalculated.json").read_text(encoding="utf-8"))
panel = Panel(Inputs([OUT, DATA]))


def rows(key):
    a = [r for r in saved if r["figure"] == key]
    return [r["label"] for r in a], np.array([[float(r["v"+str(i)]) if r["v"+str(i)] else np.nan
                                           for i in range(1, 5)] for r in a])


def canvas(title, xlab="", ylab=""):
    f, ax = plt.subplots(figsize=(9, 4.9), layout="constrained")
    ax.set(title=title, xlabel=xlab, ylabel=ylab)
    ax.grid(axis="y", alpha=.18)
    return f, ax


def save(f, name):
    f.savefig(FIG / (name + ".png"), dpi=180, facecolor="white", transparent=False)
    plt.close(f)


def grouped(name, title, labs, values, series, unit="", stack=False):
    f, ax = canvas(title, ylab=unit)
    x = np.arange(len(labs))
    values = np.asarray(values)
    bottom = np.zeros(len(labs))
    width = .75 if stack else .75 / len(series)
    for j, (label, color) in enumerate(zip(series, [BLUE, TEAL, ORANGE, GRAY])):
        xpos = x if stack else x + (j-(len(series)-1)/2)*width
        bar = ax.bar(xpos, values[:, j], width, label=label, color=color,
                     bottom=bottom if stack else None)
        ax.bar_label(bar, labels=[f"{v:g}" if v != 0 and (not stack or v>=4) else "" for v in values[:, j]],
                     label_type="center" if stack else "edge", color="white" if stack else color,
                     padding=2, fontsize=9)
        if stack:
            bottom += values[:, j]
            for i,val in enumerate(values[:,j]):
                if 0 < val < 4:
                    ax.annotate(f"{val:g}",(i,bottom[i]),xytext=(0,5),textcoords="offset points",
                                ha="center",fontsize=9,color=color)
    ax.set_xticks(x, labs, rotation=18 if max(map(len, labs)) > 8 else 0)
    ax.axhline(0, color="#666666", lw=.8)
    if len(series) > 1:
        ax.legend(loc="best", frameon=False)
    ax.margins(y=.18)
    save(f, name)


def horizontal(name, title, pairs, unit):
    f, ax = plt.subplots(figsize=(9, 5.3), layout="constrained")
    labels, vals = zip(*pairs)
    b = ax.barh(labels[::-1], vals[::-1], color=[BLUE if v >= 0 else ORANGE for v in vals[::-1]])
    ax.bar_label(b, fmt="%.2f", padding=3, fontsize=9)
    ax.set(title=title, xlabel=unit)
    ax.axvline(0, color="#666666", lw=.8)
    ax.margins(x=.15)
    ax.grid(axis="x", alpha=.18)
    save(f, name)


# Q1: recalculate retained and lost counts and industry capitalization shares.
q1 = result["Q1"]
ns = [10, 30, 50]
retained = [q1["retained"][str(n)] for n in ns]
grouped("fig01_1", "시가총액 상위권 유지 및 이탈", [f"상위 {n}개" for n in ns],
        [[r, n-r] for n,r in zip(ns,retained)], ["유지","이탈"], "종목 수", True)
labs, v = rows("fig01b")
src = Inputs([DATA])
industry = {r["code"]:r["sector"] for r in src.csv("volume_report_sectors.csv")}
caps = []
for date in ("20240327", "20260902"):
    rr = [r for r in src.csv(f"krx_{date}.csv", "cp949") if r["시장구분"] != "KONEX"]
    total = sum(int(r["시가총액"]) for r in rr)
    caps.append([round(100*sum(int(r["시가총액"]) for r in rr if industry.get(r["종목코드"])==s)/total,2) for s in labs])
grouped("fig01_2", "주요 업종 시가총액 비중", labs, np.array(caps).T, ["시작일","종료일"], "%")
# Q2: calculate original 60-day statistics and changes in variance contribution.
q2 = result["Q2"]
grouped("fig02_1", "60거래일 누적수익률의 업종 간 표준편차",
        ["처음 60개 창","마지막 60개 창"], [[round(q2["60"][k],2)] for k in ("first","last")], ["표준편차"], "%p")
ordered = sorted(q2["full"]["sectors"].items(), key=lambda x:-x[1])
horizontal("fig02_2", "업종별 누적수익률: 상·하위 5개", ordered[:5]+ordered[-5:], "%")
with (DATA/"sector_q2.csv").open(encoding="utf-8-sig") as f:
    changes = [(r["sector"],float(r["value"])) for r in csv.DictReader(f) if r["panel"]=="change"]
horizontal("fig02_3", "분산 기여분 증가 상위 5개 업종", changes, "%p²")
# Q3
q3 = result["Q3"]["10"]
grouped("fig03_1","시장 움직임에 따른 업종 간 평균 상관",["보통 날","급변일 전체","급등일","급락일"],
        [[round(q3[k]["mean"],3)] for k in ["normal","shock","up","down"]],["평균 상관"])
pairs = np.triu_indices(len(panel.labels),1)
r = [np.corrcoef(a)[pairs].mean() for a in sliding_window_view(panel.panel,60,axis=1).transpose(1,0,2)]
f, ax = canvas("60거래일 이동 평균 상관의 변화", ylab="평균 상관")
x = np.asarray(panel.dates[60:], dtype="datetime64[D]")
ax.plot(x,r,color=BLUE,lw=1.5)
ax.set_ylim(.15,.85)
f.autofmt_xdate()
save(f,"fig03_2")
# Q4
q4=result["Q4"]
grouped("fig04_1","급증 기준 및 보유 기간별 평균수익률",["2배 이상","3배 이상","5배 이상"],
        [[round(q4[c][h]["full"]["mean"],2) for h in ["5","10","20"]] for c in ["2","3","5"]],
        ["5일","10일","20일"],"%")
labs,v=rows("fig04b")
grouped("fig04_2","거래량-가격 선후관계: 기준 거래량 변경",labs,v[:,:2],
        ["급증 후 절대수익률 차이","가격 변동 후 급증 확률 차이"],"%p")
# Q5, Q6: archived presentation aggregates (see README / report for scope).
labs,v=rows("fig05")
grouped("fig05","영업이익률과 이후 20거래일 성과",labs,v[:,1:3],
        ["수익률 중앙값","시장 대비 초과수익률 중앙값"],"%")
labs,v=rows("fig06")
f,ax=canvas("실적 발표 전후 주가 반응 (발표 비교표)", "발표 기준 관측일", "%")
for j,(label,color) in enumerate(zip(["추정치 상회","추정치 하회"],[BLUE,ORANGE])):
    ax.plot([int(x) for x in labs],v[:,j],marker="o",label=label,color=color)
ax.axhline(0,color=GRAY,lw=.8); ax.axvline(0,color=GRAY,ls="--"); ax.legend(frameon=False)
save(f,"fig06")
# Q7
labs,v=rows("fig07")
grouped("fig07_1","영업이익 전망이 빗나간 방향",labs,v[:,:3],["과대","과소","일치"],"건",True)
labs,v=rows("fig07b")
f,ax=canvas("영업이익 추정 오차의 중앙 50%",ylab="추정 오차 (억 원)")
for i,label in enumerate(labs):
    lo, mid, hi, _=v[i]
    ax.vlines(i,lo,hi,color=BLUE,lw=14,alpha=.55)
    ax.scatter(i,mid,color=ORANGE,zorder=3)
    for y in (lo,mid,hi):
        ax.annotate(f"{y:g}",(i,y),xytext=(13,0),textcoords="offset points",va="center")
ax.set_xticks(range(len(labs)),labs)
ax.set_xlim(-.4,1.4)
ax.axhline(0,color=GRAY,lw=.8)
save(f,"fig07_2")
# Q8: archived 733-event presentation aggregates.
labs,v=rows("fig08")
grouped("fig08","부채비율에 따른 일간 변동성",labs,v[:,:2],["저부채","고부채"],"%")
# Q9
labs,v=rows("fig09")
grouped("fig09_1","저PBR 종목과 종료일 판정",labs,v[:,:3],["1배 미만","1배 이상","미확인"],"종목",True)
with (DATA/"pharma_sector_low_pbr_results.csv").open(encoding="utf-8-sig") as f:
    rr = list(csv.DictReader(f))
values=[[float(r["screened_return_pct"]) for r in rr if r["low_pbr"]=="True" and r["roe_group"]==g
         and r["screened_return_pct"] and np.isfinite(float(r["screened_return_pct"]))] for g in ["양수","음수"]]
f,ax=canvas("저PBR 종목: 시작일 ROE별 이후 수익률",ylab="수익률 (%)")
ax.boxplot(values,positions=[1,2],widths=.35,patch_artist=True,boxprops={"facecolor":"#d1e3f0"})
for j, vals in enumerate(values):
    ax.scatter(j+1+np.linspace(-.10,.10,len(vals)),vals,s=19,alpha=.7,color=BLUE)
ax.set_xticks([1,2],[f"ROE 양수 (n={len(values[0])})",f"ROE 음수 (n={len(values[1])})"])
ax.axhline(0,color=GRAY,lw=.8); save(f,"fig09_2")
# Appendix
f,ax=canvas("거래량 2배 이상 급증 뒤 평균수익률","보유 기간","평균수익률 (%)")
for g,label,color in [("full","전체",BLUE),("pharma","제약",ORANGE)]:
    h=[5,10,20]; ax.plot(h,[q4["2"][str(i)][g]["mean"] for i in h],marker="o",label=label,color=color)
ax.set_xticks([5,10,20],["5일","10일","20일"]); ax.axhline(0,color=GRAY,lw=.8); ax.legend(frameon=False)
save(f,"fig10_appendix")
print("Generated 17 figures.")
