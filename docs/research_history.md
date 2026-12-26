# 금융통계 기말 프로젝트 · 한국 주식시장 2년 반 (2024.03–2026.09)

[최종 보고서 추가 분석 코드와 실행 방법](../code/additional_analysis/README.md) · 공통 1–4, 재무 1–5, 2025년 7월 시세 공백 점검

학교 서버에 보관된 네이버 금융 종목별 HTML에서 일별 종가와 거래량을 추출해, **2024년 3월 27일부터 2026년 9월 2일까지** 코스피·코스닥 시장의 변화를 분석했다. 1차 발표는 전체 시장 공통 질문 4개를, 2차 발표는 제약업종 재무제표 질문 5개를 다룬다.

> **▶ [2차 발표 슬라이드 · 제약업종 재무제표](https://byj8815-netizen.github.io/stock_research/docs/presentations/second_presentation_pharma_financials.html)**
>
> **▶ [1차 발표 슬라이드 · 한국 주식시장](https://byj8815-netizen.github.io/stock_research/docs/presentations/first_presentation_market_analysis.html)** · [GitHub Pages](https://byj8815-netizen.github.io/stock_research/)
>
> 위 링크에서 로그인 없이 슬라이드를 열 수 있다. 좌우 방향키로 넘긴다.

- **발표 자료 원본** · [1차 HTML](presentations/first_presentation_market_analysis.html) · [2차 HTML](presentations/second_presentation_pharma_financials.html)
- **실행과 검증** · [1차 연구 실행 안내](run_market_research.md) · [2차 연구 실행 안내](../code/q05_q09_financial/README.md) · [자료 결함 처리 기록](data_quality_log.md) · [연구 정의 메모](research_definition_notes.md)

## 2차 발표 · 제약업종 재무제표 질문 5개

서버의 업종 연결표에서 **제약으로 분류된 158종목**을 대상으로 했다. 발표에는 별도로 선정한 **제약·바이오 20종목**의 결과도 함께 담았다. 서버에 저장된 네이버 기업실적분석 표와 일별 시세를 기본으로 사용하고, 실적 공개일과 재무 수치는 기업 공시 및 IR 자료를 대조했다. 저PBR 판정에는 기준일 KRX 시가총액과 당시 공개된 장부자본을 사용했다.

| 질문 | 제약업종 분석 결과 |
| --- | --- |
| 1. 영업이익률과 수익률 | 이후 20거래일 수익률 중앙값은 이익률 **상승 집단 −0.46%, 하락 집단 −1.54%**였다. 같은 분기에 이익률이 높은 집단은 −0.55%, 낮은 집단은 −1.61%였다. |
| 2. 실적 발표 뒤 주가 반응 | 공개일과 시세를 연결한 1,429건을 추적했다. 직접 발표 표본에서 10거래일 뒤 누적 수익률 중앙값은 **추정 상회 +1.88%, 하회 −1.56%**였다. 반응 종료 시점은 특정하지 못했다. |
| 3. 영업이익 추정 오차 | 추정치와 실제치가 모두 있는 직접 발표 96건에서 **과대 47건, 과소 48건, 일치 1건**이었다. 발표 30일 전과 1일 전을 비교할 수 있었던 82건에서는 상향 37건, 하향 38건, 유지 7건이었다. |
| 4. 부채비율과 변동성 | 156종목의 종목·분기 관측 733건을 분석했다. 급락일 변동성 중앙값은 부채비율 낮은 집단 3.02%, 높은 집단 2.76%였다. 부채비율과 급락일 변동성의 순위상관은 −0.039였다. |
| 5. 저PBR의 이후 성과 | 시작 PBR을 판정한 133종목 중 **37종목(27.82%)**이 1배 미만이었다. 종료 PBR을 확인한 36종목 모두 1배 미만에 머물렀다. 수익률을 비교한 표본의 중앙값은 시작 ROE 양수 집단 −22.74%, 음수 집단 −37.44%였다. |

실행에 쓰인 공개일 달력, 재무 스냅샷, 복구 시세, 외부 공시 검토표의 준비 방법과 연구별 스크립트는 [2차 연구 실행 안내](../code/q05_q09_financial/README.md)에 있다.

## 1차 발표 · 전체 시장 공통 질문 4개

수집 날짜 폴더 591개를 점검했다. 이전 거래일 시세가 반복된 41일을 분석 달력에서 제외하고, 부분 수집된 7일의 누락 관측 **9,293건**을 KRX 시세로 복구했다. 최종 분석 달력은 **550거래일**이다. 복구판 거래량 분석 자료에는 2,586종목이 들어 있으며, 종가와 거래량이 모두 있는 종목·거래일 조합은 1,345,561건이다.

| 질문 | 주요 결과 |
| --- | --- |
| 1. 시가총액 순위는 얼마나 바뀌었는가 | 시작일 상위 30종목 중 **20종목이 잔류**, 10종목이 진입하고 10종목이 이탈했다. 신규 진입 10종목 중 전기장비가 3종목이었다. |
| 2. 업종 간 수익률 격차는 벌어졌는가 | 41개 업종에서 전기장비 누적 수익률은 **+177.73%**, 방송과엔터테인먼트는 **−48.97%**였다. 종료일 누적 수익률의 업종 간 표준편차는 44.07%p였다. 최근 60거래일 수익률의 업종 간 표준편차는 초반 평균 7.90%p에서 후반 평균 10.78%p로 커졌다. |
| 3. 업종들은 같이 움직였는가 | 일간 수익률의 업종 쌍 평균 상관은 **급변일 0.856, 보통 날 0.394**였다. 60거래일 이동 상관의 초반 평균은 0.566, 후반은 0.715였다. |
| 4. 거래량 급증 뒤 주가는 어떻게 움직였는가 | 직전 20거래일 평균의 2배 이상을 급증으로 잡으면 이후 **5·10·20거래일 평균 수익률은 각각 +0.51%, +0.53%, +0.27%**였다. 급증 뒤 5일간 가격 변동 폭은 비교 기준을 바꿔도 더 컸고, 주가가 크게 움직인 뒤의 급증 확률 차이는 기준에 따라 부호가 바뀌었다. |

## 폴더 구조

| 폴더 | 역할 |
| --- | --- |
| [code/preprocessing/](../code/preprocessing) | 원본 HTML 구조와 시세 검증, 종목 마스터·업종 연결, 일별 CSV 추출, 부분 수집 진단과 KRX 복구 |
| [code/market_cap_analysis/](../code/market_cap_analysis) | 시가총액 상위권 교체, 업종별 순위 이동과 시가총액 비중 |
| [code/inter_sector_return_analysis/](../code/inter_sector_return_analysis) | 업종별 일간·누적 수익률, 60거래일 수익률 격차 |
| [code/sector_comovement_analysis/](../code/sector_comovement_analysis) | 업종 쌍 상관행렬, 이동 상관, 시장 급변일과 보통 날 비교 |
| [code/volume_surge_and_price_movement_analysis/](../code/volume_surge_and_price_movement_analysis) | 거래량 급증 분석과 업종·급증 기준을 바꿔 볼 수 있는 HTML |
| [code/q05_q09_financial/](../code/q05_q09_financial) | 제약업종 재무자료 추출, 공시 검증과 재무제표 질문 5개 분석 |
| [docs/presentations/](presentations) | 발표 HTML과 시가총액 순위 상세 HTML |
| [docs/](.) | 실행 안내, 결측·이상치 처리 기록, 연구 정의 메모 |

## 재현 방법

Linux 또는 WSL의 Bash에서 저장소를 내려받고, Python 가상환경에 [필요한 패키지](../requirements.txt)를 설치한다.

```bash
git clone https://github.com/byj8815-netizen/stock_research.git
cd stock_research
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p data/krx output
```

**시가총액 분석**은 `data/krx/`에 KRX 전종목 시세 파일 `krx_20240327.csv`와 `krx_20260902.csv`를 두고 실행한다.

```bash
python code/market_cap_analysis/analyze_market_cap_ranks.py --input data/krx --output output
```

**업종·거래량 분석**에서는 복구한 `krx_volume/`을 업종 수익률과 거래량 분석에 공통으로 쓴다. 업종 동조화는 업종 수익률 스크립트가 생성한 결과 폴더를 읽는다.

```bash
RECOVERED="/실제/복구_결과/krx_volume"
python code/inter_sector_return_analysis/analyze_sector_dispersion.py --input "$RECOVERED" --output output

SECTOR_RESULT="/실제/sector_dispersion_결과_폴더"
python code/sector_comovement_analysis/analyze_sector_comovement.py --input "$SECTOR_RESULT"
python code/volume_surge_and_price_movement_analysis/build_volume_price_report.py --input "$RECOVERED" --output output
```

업종 수익률 스크립트가 마지막에 출력한 HTML 경로에서 **HTML을 담고 있는 폴더**를 `SECTOR_RESULT`에 지정한다. 원본 HTML 추출부터 시작하는 명령, KRX 복구 파일의 이름, 출력 CSV·HTML, 오류 대응은 [1차 연구 실행 안내](run_market_research.md)를 참고한다.

저장소에는 분석 코드, 종목별 업종 연결표, 발표 HTML이 들어 있다. 학교 서버 원본 HTML, 종목 마스터, KRX 다운로드 파일과 전체 일별 산출물은 별도로 준비해야 한다. 초기 원본 목록 조사와 날짜 점검에 사용한 서버 스크립트의 파일명은 [전처리 안내](../code/preprocessing/README.md)에 기록했다.

## 분석 규칙과 자료 출처

- **시가총액 순위** · 두 기준일의 KRX 공식 시가총액을 종목코드로 연결했다. 코스피·코스닥 우선주를 포함했다.
- **분석 달력과 업종** · 종목별 업종 연결표를 사용했다. 업종 수익률과 동조화는 매일 유효 종목이 5개 이상인 41개 업종을 고정해 549일의 일간 수익률을 비교했다.
- **업종 수익률과 격차** · 업종 내 종목의 일간 수익률을 동일 비중으로 평균하고 복리로 누적했다. 기간 누적 수익률과 최근 60거래일 수익률의 업종 간 표준편차를 각각 구했다.
- **동조화** · 41개 업종을 동일 비중으로 평균한 일간 수익률의 절댓값 상위 10%를 급변일로 삼았다. 820개 업종 쌍의 피어슨 상관을 한 번씩 계산해 평균했다.
- **거래량 급증** · 당일 거래량을 직전 20거래일 평균과 비교하고, 전일 거래량·7일과 60일 평균·20일 중앙값으로도 계산했다. 일별 자료에서 관찰되는 선후 관계를 비교했다.
- **시세와 배당** · 수익률은 미수정 종가 기준이며 배당은 제외했다. 결측이나 가격 단절이 있는 구간은 분석별 유효 조건에 따라 처리했다.
- **원문 자료** · 시가총액 상위 30위 진입·이탈과 업종별 등락을 설명하는 데 참고한 기업 공시·IR·기관 자료는 [1차 발표 슬라이드](https://byj8815-netizen.github.io/stock_research/docs/presentations/first_presentation_market_analysis.html)의 해당 페이지에 링크했다.
