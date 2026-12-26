# 한국 주식시장의 업종별 성과와 제약기업의 실적·주가

금융통계 기말 보고서 · 왕동욱 · 2024-03-27 ~ 2026-09-02

**[최종 보고서 읽기](report/report.md)** · [AI 사용 기록](docs/ai_log.md) · [이전 연구 과정](docs/research_history.md)

## 아홉 질문의 결론

| 질문 | 한 문장 결론 |
|---|---|
| [공통 1](report/report.md#공통-1) | 시가총액 상위 30종목 중 20개가 남았고 신규 진입 10개 중 3개가 전기장비였으며, 두 시점 공통 2,496종목의 순위 이동 폭 중앙값은 194계단이었다. |
| [공통 2](report/report.md#공통-2) | 60거래일 누적 수익률의 업종 간 표준편차는 초반 7.90%p에서 후반 10.78%p로 2.88%p 커졌다. |
| [공통 3](report/report.md#공통-3) | 60일 이동 평균 상관은 0.262~0.759였고 급락일 상관은 보정 전 0.624로 보통 날 0.394보다 높았지만 시장 분산비로 보정하면 0.382로 낮아졌다. |
| [공통 4](report/report.md#공통-4) | 거래량 2배 급증 뒤 5일 절대 수익률은 평소보다 1.75%p 컸고 주가가 3% 이상 움직인 뒤 5일 내 급증 확률도 2.03%p 높아 한쪽이 항상 앞서지는 않았다. |
| [재무 1](report/report.md#재무-1) | 직전 이익률이 높고 더 개선된 집단의 20일 수익률 중앙값이 −0.04%로 가장 높았으며, 낮았다가 상승한 집단(−1.08%)도 높았다가 하락한 집단(−1.45%)보다 앞섰다. |
| [재무 2](report/report.md#재무-2) | 95건의 연결 표본에서 10일 후에도 상회 집단이 2.98%p 앞섰고, 이후 격차 변화가 0.50%p 이내로 유지되는 시점은 관찰 기간 안에 확인되지 않았다. |
| [재무 3](report/report.md#재무-3) | 직접 발표 13종목 중 삼성바이오로직스의 절대 오차 중앙값이 359억 원으로 가장 컸고 전체 96건의 과대·과소는 47건·48건, 마지막 한 달의 상향·하향은 37건·38건이었다. |
| [재무 4](report/report.md#재무-4) | 급락일 변동성 중앙값은 고부채 2.76%, 저부채 3.02%였고 부채비율과 변동성의 순위 상관은 −0.039로 약했다. |
| [재무 5](report/report.md#재무-5) | 시작일 PBR 확인 133종목 중 저PBR 37종목(27.82%) 중 종료일 확인이 가능한 36개 모두 1배 미만이었고 ROE 양수 집단의 수익률 중앙값이 14.70%p 높았다. |

## 저장소 구조

- `report/report.md`: 최종 보고서 (목차, 그림, 표, 수식, 참고문헌)
- `code/`: 번호순 실행 스크립트
- `data/processed/`: 분석용 정제 CSV와 압축 시세 패널
- `figures/`: 최종 보고서의 번호별 그림 17개
- `docs/ai_log.md`: AI 사용 기록
- `code/` 하위 폴더: 원자료 추출·전처리, 질문별 기존 분석 코드, 재계산 모듈.
- `docs/presentations/`: 기존 발표 HTML과 연구 기록.
- `requirements.txt`, `.gitignore`: 실행 패키지와 원자료·개인 설정 제외 규칙.

## 실행 방법

Python 3.10 이상과 한글 글꼴이 필요하다. Linux에서는 `fonts-noto-cjk`를 설치하거나 `STOCK_FONT` 환경 변수에 한글 글꼴 파일 경로를 지정한다. Windows는 맑은 고딕을 자동 탐지한다.

```bash
git clone https://github.com/byj8815-netizen/stock_research.git
cd stock_research
python -m pip install -r requirements.txt
python code/01_load.py
python code/02_clean.py
python code/03_analyze.py
python code/04_figures.py
python code/05_verify.py
python code/06_check_report_format.py
```

01은 정제 CSV를 로컬 캐시로 변환하고, 02는 시세 및 업종 수를 확인하며, 03은 아홉 질문의 추가 분석을 재계산한다. 04는 그림 17개를 다시 생성하고, 05는 보고서 수치 59개와 PNG 17개의 크기·배경을 검사한다. 06은 보고서의 표 번호, 열 수, 그림 링크, 수식 구분 기호, 전체 수치표 CSV 링크를 검사한다. 결과 JSON과 임시 파일은 `outputs/final/`에 저장한다. 글꼴·라이브러리 버전에 따라 픽셀 모양이 조금 달라질 수 있다.

### 원자료 경로로 실행할 경우

학교 서버의 원본 HTML은 공개 저장소에 넣지 않았다. 정제 자료 기반의 위 실행에는 서버 연결이 필요 없다. 원본부터 다시 분석하려면 원자료 접근 권한과 별도 추출·복구 자료가 필요하다. 예를 들어 Linux에서는 `export STOCK_RAW_ROOT=/mnt/data/stock`으로 원자료 경로를 지정하고 [시장 원본 추출 실행 안내](docs/run_market_research.md), [재무 분석 실행 안내](code/q05_q09_financial/README.md)의 각 스크립트 인자에 해당 경로를 전달한다. 원자료는 읽기 전용이며, 로그와 결과는 별도 경로에 쓴다.

### 재현 범위와 자료 형식

- `price_panel.csv.gz`: 종목별 종가·거래량 두 행, 550개 관측일 열. 기존 시세 패널을 수치 손실 없이 CSV로 압축했으며 결측과 무거래를 보존한다.
- 제출용 CSV는 UTF-8-SIG 인코딩이다. 종목코드는 문자열로 읽는다.
- `figure_values.csv`는 figure·label·v1~v4로 구성된 발표 및 본문 그림 집계표이며, 열의 의미는 04_figures.py에 명시했다. `sector_q2.csv`는 업종별 집계표다.
- [report_tables/](data/processed/report_tables/)는 보고서에서 접거나 나누어 표시한 표의 전체 집계값 및 파일 목록이다. 기존 분석용 정제 자료와 구분되는 보고서 수치표이며 새 원자료가 아니다.
- 정제 자료로 검증 가능한 분석과 이전 발표 집계로 그리는 그림을 구분했다. 특히 발표 직접 비교의 106건 원자료 전체 및 부채비율 최초 집계 733건의 원자료 전부, 일부 장기 추정치 수정 경로 및 거래량 선후관계의 모든 원시 이벤트는 현재 공개 정제본만으로 처음부터 재계산할 수 없다. 이러한 집계 그림은 실제 저장된 수치로 다시 그리며, 추가 분석 59개 수치 검증과 구별한다.
- 2025-07-02~31은 원본 수집 폴더가 없어 보간하지 않았다. 공백을 제외한 민감도도 별도 계산한다.

## 그림 코드 데이터 대응표

그림 생성 코드는 모두 [code/04_figures.py](code/04_figures.py), 재계산 코드는 [code/03_analyze.py](code/03_analyze.py)이며, 원 분석 코드의 대응표는 [보고서 부록](report/report.md#그림의-재현-범위)에 있다. CSV는 달리 표시하지 않은 경우 `data/processed/` 기준이다.

| 그림 번호 | PNG 파일 (figures/) | 코드 | 분석 CSV/입력 | 재현 종류 |
|---|---|---|---|---|
| 1-1·1-2 | [fig01_1.png](figures/fig01_1.png), [fig01_2.png](figures/fig01_2.png) | `04_figures.py` | krx_20240327.csv, krx_20260902.csv, volume_report_sectors.csv | 재계산 |
| 2-1·2-2 | [fig02_1.png](figures/fig02_1.png), [fig02_2.png](figures/fig02_2.png) | `04_figures.py` | price_panel.csv.gz | 재계산 |
| 2-3 | [fig02_3.png](figures/fig02_3.png) | `04_figures.py` | sector_q2.csv | 저장된 업종별 집계 |
| 3-1·3-2 | [fig03_1.png](figures/fig03_1.png), [fig03_2.png](figures/fig03_2.png) | `04_figures.py` | price_panel.csv.gz | 재계산 |
| 4-1 | [fig04_1.png](figures/fig04_1.png) | `04_figures.py` | price_panel.csv.gz | 재계산 |
| 4-2 | [fig04_2.png](figures/fig04_2.png) | `04_figures.py` | figure_values.csv | 저장된 비교 집계 |
| 5 | [fig05.png](figures/fig05.png) | `04_figures.py` | figure_values.csv; margin_events.csv, pharma_sector_margin_gap_review.csv, pharma_sector_margin_price_recovered_windows.csv | 그림은 발표 집계, 추가 분석은 재계산 |
| 6 | [fig06.png](figures/fig06.png) | `04_figures.py` | figure_values.csv; forecast_events.csv, pharma_sector_calendar.csv, q2_event_audit.csv, price_panel.csv.gz | 그림은 발표 집계, 연결 표본 재계산 |
| 7-1·7-2 | [fig07_1.png](figures/fig07_1.png), [fig07_2.png](figures/fig07_2.png) | `04_figures.py` | figure_values.csv; forecast_events.csv | 저장된 집계와 추정오차 검증 |
| 8 | [fig08.png](figures/fig08.png) | `04_figures.py` | figure_values.csv; docs/presentations/second_presentation_pharma_financials.html, price_panel.csv.gz | 733건 발표 집계 / 부분 민감도 재계산 |
| 9-1·9-2 | [fig09_1.png](figures/fig09_1.png), [fig09_2.png](figures/fig09_2.png) | `04_figures.py` | figure_values.csv; pharma_sector_low_pbr_results.csv | 시작·종료 집계 및 종목별 분포 |
| 10 (부록) | [fig10_appendix.png](figures/fig10_appendix.png) | `04_figures.py` | price_panel.csv.gz | 재계산 |
