# 한국 주식시장 2년 반 분석

**[1차 발표자료 · 한국 주식시장](https://byj8815-netizen.github.io/stock_research/reports/first_presentation_market_analysis.html)**

**[2차 발표자료 · 제약업종의 재무제표와 주가](https://byj8815-netizen.github.io/stock_research/reports/second_presentation_pharma_financials.html)**
로그인이나 다운로드 없이 브라우저에서 열 수 있습니다. ← → 키로 슬라이드를 넘깁니다.

**[처음 실행하는 사람을 위한 안내](docs/run_market_research.md)** · 입력 파일 준비, 전처리, 연구 1~4 실행 명령과 결과 확인 방법을 정리했다.

코스피·코스닥의 2024-03-27부터 2026-09-02까지의 데이터를 사용했다. 원본 HTML 정제와 KRX를 이용한 7일 복구를 거쳐 확보한 분석 달력은 550거래일이다. 이 저장소는 연구에 사용한 파이썬 코드, 업종 연결표, HTML 화면의 소스 파일을 모은 것이다.

| 연구 | 실제 작업 코드와 주요 결과 |
|---|---|
| 공통 전처리 | [preprocessing](preprocessing). 원본 HTML 구조 확인, 종목 범위와 업종 연결, 시세 검증, 일별 파일 생성, 부분 수집 진단 및 KRX 복구에 사용한 코드다. |
| 1. 시가총액 순위 | [market_cap_analysis](market_cap_analysis). KRX 두 기준일 시세로 순위, 진입·이탈, 업종별 순위 이동과 시총 비중, 상위 10·30·50위 잔류를 계산한다. |
| 2. 업종 간 수익률 격차 | [inter_sector_return_analysis](inter_sector_return_analysis). 종목별 종가를 업종별 일간 수익률로 변환하고 누적 성과와 60거래일 분산을 계산한다. HTML과 공통 수익률 CSV를 만든다. |
| 3. 업종 간 동조화 | [sector_comovement_analysis](sector_comovement_analysis). 연구 2의 일간 수익률을 읽어 상관행렬, 이동 상관, 급변일 비교와 두 연구의 통합 HTML을 만든다. |
| 4. 거래량과 가격 | [volume_surge_and_price_movement_analysis](volume_surge_and_price_movement_analysis). 원본 추출·급증 분석, 복구 전후 비교, 급증 정의와 업종을 바꿔 볼 수 있는 HTML을 만든다. |
| 5–9. 재무제표 연구 | [q05_q09_financial](q05_q09_financial). 제약업종과 선정 20종목의 영업이익률, 실적 발표 전후 수익률, 추정 오차, 부채비율과 변동성, 저PBR을 분석한다. 일별 재무자료 추출과 결측 검증 코드도 포함한다. |

## 실행 준비

발표와 재현에 필요한 [자료 결함 처리 기록](docs/data_quality_log.md)과 [연구 질문별 정의 메모](docs/research_definition_notes.md)를 함께 제공한다.

저장소 루트에서 Python 환경을 준비한다.

```bash
python3 -m pip install -r requirements.txt
```

학교 원본 HTML, KRX 다운로드 파일, 종목 마스터, 대용량 산출물은 별도 입력으로 준비한다. 아래 명령의 `data/`는 입력 경로 예시이며, 원본 HTML은 서버의 `/mnt/data/stock`을 사용한 경우다. 예전 실험용 코드는 당시 서버 경로가 기본값으로 남아 있으므로 해당 코드의 입력 경로를 확인한 뒤 실행한다.

## 공통 전처리. 원본에서 분석용 일별 파일까지

`data/master.csv`에는 검증된 종목 마스터를 둔다. 기존 분석 결과 폴더가 있으면, 아래 기초 분석을 건너뛰고 해당 폴더를 쓸 수 있다. 복구 전후 분석의 원본 코드는 `--source`로 지정할 수 있고, 기존 결과의 `settings.json`에 기록된 마스터 경로가 현재 환경에서 유효해야 한다.

```bash
python3 preprocessing/panel/stock_full_volume_research.py --source /mnt/data/stock --master "$PWD/data/master.csv" --parser preprocessing/quote_validation/step09a3_validate_html_extraction.py --helper preprocessing/quote_validation/step09b1_build_small_timeseries.py --out-root output --run-name baseline
python3 preprocessing/recovery/stock_partial_audit.py --root /mnt/data/stock --shards output/baseline/daily_shards
```

진단에서 출력한 폴더의 `missing_candidates.csv`를 아래 `AUDIT`에 지정한다. `data/krx/`에는 복구 대상 7일의 전종목 시세 CSV를 `krx_YYYYMMDD.csv` 형식으로 둔다. 각 명령이 출력한 실제 결과 경로를 `PILOT`, `BATCH`에 사용한다.

```bash
AUDIT="/path/to/partial_audit/missing_candidates.csv"
python3 preprocessing/recovery/build_krx_recovery.py --shard output/baseline/daily_shards/2024-11-22.csv --audit "$AUDIT" --krx data/krx/krx_20241122.csv --output output/pilot
python3 preprocessing/recovery/build_krx_recovery_batch.py --input data/krx --shards output/baseline/daily_shards --audit "$AUDIT" --output output/batch
PILOT="/path/to/verified/recovered_20241122.csv"
BATCH="/path/to/recovery_batch"
python3 preprocessing/recovery/merge_recovered_days.py --pilot "$PILOT" --batch "$BATCH" --output output/recovered_7days.csv
python3 preprocessing/panel/rerun_volume_with_recovery.py --baseline output/baseline --recovery output/recovered_7days.csv
```

## 1. 시가총액

`data/krx/`에 `krx_20240327.csv`와 `krx_20260902.csv`를 둔다.

```bash
python3 market_cap_analysis/analyze_market_cap_ranks.py --input data/krx --output output
python3 market_cap_analysis/market_cap_endpoint_comparisons.py --input data/krx --output output
```

비교는 연구에 사용한 두 날짜의 공식 시가총액과 당시 업종 연결표를 바탕으로 한다. 20·60거래일 평균과 무작위 기준선 비교에는 일별 시가총액 입력이 추가로 필요하다.

## 2–4. 복구된 일별 파일로 본 분석 실행

복구 재분석 결과의 `krx_volume/` 경로를 Q2와 Q4의 공통 입력으로 연결한다. Q3은 Q2가 생성한 `sector_daily_returns_fixed.csv`가 있는 결과 폴더를 입력으로 사용한다. 이전 거래량 보고서 생성 코드는 `volume_surge_and_price_movement_analysis/earlier_reports/`에 있다.

```bash
RECOVERED="/path/to/volume_recovery_analysis/krx_volume"
python3 inter_sector_return_analysis/analyze_sector_dispersion.py --input "$RECOVERED" --output output
python3 sector_comovement_analysis/analyze_sector_comovement.py --input "/path/to/sector_dispersion"
python3 volume_surge_and_price_movement_analysis/build_volume_price_report.py --input "$RECOVERED" --output output
```

## 5–9. 재무표 추출

```bash
python3 q05_q09_financial/audit_financial_html.py
python3 q05_q09_financial/extract_financial_history.py --archive /mnt/data/stock --calendar "$RECOVERED/collection_quality.csv" --master data/master.csv --output output
```

추출 결과는 날짜별 압축 CSV와 커버리지 표다. 추정 표시와 실제치 후보를 구별하며, 추정 오차를 계산할 때는 발표일 이후에 관측한 추정치를 제외해야 한다.

## HTML 소스

[reports](reports)의 두 HTML은 브라우저에서 열 수 있다. 거래량 대시보드의 생성기는 연구 4 폴더에 있고, 업종 격차와 동조화 HTML의 생성기는 연구 2·3의 분석 코드 안에 있다.
