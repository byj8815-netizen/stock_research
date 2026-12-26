# 1차 연구 코드 실행 안내

2024-03-27~2026-09-02 코스피·코스닥 연구를 실행하는 방법이다. [1차 발표자료](https://byj8815-netizen.github.io/stock_research/docs/presentations/first_presentation_market_analysis.html)에서 결과를 먼저 볼 수 있다.

## 1. 실행 환경과 자료 준비

명령은 Linux 또는 WSL의 Bash 터미널에서 실행한다. 전처리의 복구 재분석은 변경하지 않은 일별 파일을 심볼릭 링크로 참조한다. 전처리를 마친 입력이 있다면 Q1~Q4는 준비된 파일로 각각 실행할 수 있다.

```bash
git clone https://github.com/byj8815-netizen/stock_research.git
cd stock_research
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p data/krx output
```

| 무엇을 돌릴 때 | 필요한 입력 | 준비 방법 |
|---|---|---|
| Q1 시가총액 | `data/krx/krx_20240327.csv`, `data/krx/krx_20260902.csv` | [KRX 정보데이터시스템](https://data.krx.co.kr/)의 전종목 시세에서 각 기준일 CSV를 받는다. 각 파일에 코스피와 코스닥이 모두 있어야 하며 `종목코드`, `종목명`, `시장구분`, `시가총액` 열이 필요하다. |
| 원본부터 전처리 | `날짜/종목코드.html` 구조의 원본, 검증한 종목 마스터 | 원본을 읽을 수 있는 경로를 `ARCHIVE`로 지정한다. 종목 마스터는 기존 `step08g4_master_universe.csv`를 `data/master.csv`로 복사하거나 아래 `MASTER`에 실제 절대경로를 지정한다. |
| 부분 수집 복구 | 7일의 KRX 전종목 시세 CSV, 기초 추출 결과 | `data/krx/krx_YYYYMMDD.csv` 형식으로 둔다. 대상일은 2024-09-04, 09-11, 10-15, 10-18, 11-21, 11-22, 2025-08-08이다. |
| Q2 업종 수익률·Q4 거래량 | 복구 결과 폴더 `krx_volume/` | 안에 `collection_quality.csv`와 `daily_shards/YYYY-MM-DD.csv`가 있어야 한다. 기존에 복구한 자료가 있으면 그 폴더를 사용한다. |
| Q3 업종 동조화 | Q2의 결과 폴더 | `sector_daily_returns_fixed.csv`와 업종 격차 관련 CSV가 같은 폴더에 있어야 한다. |

[종목별 업종 연결표](../data/processed/repro_data/volume_report_sectors.csv)는 저장소에 포함돼 있다. 학교 서버 원본, 종목 마스터, 외부에서 받은 KRX CSV와 전체 일별 결과는 별도 입력이다. 초기 목록 조사부터 재현하려면 [전처리 안내에 적힌 서버 원본 스크립트](../code/preprocessing/README.md)도 필요하다.

## 2. 공통 전처리

이미 `krx_volume/`이 있으면 이 절을 건너뛸 수 있다. 원본부터 실행하는 경우 `ARCHIVE`와 `MASTER`를 실제 경로에 맞게 지정한다.

```bash
ARCHIVE=/mnt/data/stock
MASTER="$PWD/data/master.csv"
BASELINE="$PWD/output/baseline"

python code/preprocessing/panel/stock_full_volume_research.py \
  --source "$ARCHIVE" --master "$MASTER" \
  --parser code/preprocessing/quote_validation/step09a3_validate_html_extraction.py \
  --helper code/preprocessing/quote_validation/step09b1_build_small_timeseries.py \
  --out-root "$PWD/output" --run-name baseline

python code/preprocessing/recovery/stock_partial_audit.py \
  --root "$ARCHIVE" --shards "$BASELINE/daily_shards"
```

진단 마지막 줄의 폴더에는 `missing_candidates.csv`가 있다. 그 경로를 `AUDIT`에 넣고 실행한다. 이미 만들어 둔 `baseline`을 쓰는 경우 `settings.json`의 마스터 경로와 `daily_shards/`가 현재 환경에서도 읽히는지 확인한다. 새로 추출할 때는 다른 실행 이름을 쓰면 기존 결과와 구분할 수 있다.

```bash
AUDIT="/실제/진단결과/missing_candidates.csv"

python code/preprocessing/recovery/build_krx_recovery.py \
  --shard "$BASELINE/daily_shards/2024-11-22.csv" --audit "$AUDIT" \
  --krx data/krx/krx_20241122.csv --output output/pilot

python code/preprocessing/recovery/build_krx_recovery_batch.py \
  --input data/krx --shards "$BASELINE/daily_shards" \
  --audit "$AUDIT" --output output/batch
```

첫 명령이 출력한 `recovered_20241122.csv`의 경로를 `PILOT`에, 두 번째 명령이 출력한 `recovery_batch_...` 폴더를 `BATCH`에 넣는다.

```bash
PILOT="/실제/검증결과/recovered_20241122.csv"
BATCH="/실제/recovery_batch_폴더"

python code/preprocessing/recovery/merge_recovered_days.py \
  --pilot "$PILOT" --batch "$BATCH" --output output/recovered_7days.csv

python code/preprocessing/panel/rerun_volume_with_recovery.py \
  --baseline "$BASELINE" --recovery output/recovered_7days.csv
```

합치기 결과는 **16,653행, 그중 새로 복구한 관측 9,293건**이다. 마지막 명령의 `Output:` 줄에 나온 폴더 안의 `krx_volume/`을 아래 4절의 `RECOVERED`에 지정한다. 만들어진 폴더를 다른 컴퓨터로 옮길 때는 일별 CSV의 링크 대상 파일까지 함께 확보한다.

## 3. Q1 시가총액 분석

Q1은 두 기준일의 KRX 자료만 준비하면 공통 전처리와 별개로 실행할 수 있다.

```bash
python code/market_cap_analysis/analyze_market_cap_ranks.py --input data/krx --output output
python code/market_cap_analysis/market_cap_endpoint_comparisons.py --input data/krx --output output
```

- `market_cap_ranks_…/top30_changes.csv`에서 상위 30위 진입·잔류·이탈을, `sector_rank_movement.csv`에서 업종별 순위 이동을 확인한다.
- `endpoint_comparisons_…/top_n_retention.csv`에는 상위 10·30·50위 잔류 결과가, `sector_market_cap_share.csv`에는 업종별 시가총액 비중이 들어 있다.
- 연구에 쓴 두 날짜 자료라면 상위 30위 **잔류 20개·진입 10개·이탈 10개**가 출력된다.

## 4. Q2~Q4 업종 수익률·동조화·거래량

```bash
RECOVERED="/실제/volume_recovery_analysis_폴더/krx_volume"
python code/inter_sector_return_analysis/analyze_sector_dispersion.py --input "$RECOVERED" --output output
```

**Q2**는 마지막 줄에 `sector_return_dispersion.html`의 경로를 출력한다. Q3을 실행할 때는 이 HTML이 들어 있는 `sector_dispersion_…/` **폴더 경로**를 사용한다. HTML에는 업종별 누적 수익률과 수익률 격차가 나오고, 같은 폴더의 `sector_daily_returns_fixed.csv`에는 41개 고정 업종의 549거래일 일간 수익률이 저장된다.

```bash
SECTOR_RESULT="/실제/sector_dispersion_폴더"
python code/sector_comovement_analysis/analyze_sector_comovement.py --input "$SECTOR_RESULT"
python code/volume_surge_and_price_movement_analysis/build_volume_price_report.py --input "$RECOVERED" --output output
```

- **Q3** 결과는 Q2 폴더 아래 `sector_comovement_…/`에 생긴다. `sector_gap_and_comovement.html`에서 업종 간 상관과 움직임을, `regime_summary.csv`에서 급변일과 보통 날의 집계를 확인한다.
- **Q4** 결과는 `output/volume_price_report_…/volume_price_lead_lag.html`이다. 브라우저에서 업종, 급증 기준과 배율을 바꾸며 급증 후 5·10·20거래일 수익률을 볼 수 있다. 전처리 재분석의 `comparison.csv`에는 복구 전후 비교가 저장된다.

## 5. 실행이 멈췄을 때

| 표시 또는 증상 | 확인할 것 |
|---|---|
| `ModuleNotFoundError` | 가상환경이 활성화됐는지, 같은 환경에서 `python -m pip install -r requirements.txt`를 실행했는지 확인한다. |
| `No dated CSV/TSV shards` | `--shards`에는 기초 실행 폴더 자체가 아니라 그 안의 `daily_shards/`를 지정한다. |
| `Expected the verified 550…` | Q2·Q4 입력이 복구된 `krx_volume/`인지 확인한다. 코드는 지정된 연구 기간의 550거래일 자료를 기준으로 검증한다. |
| `Expected the verified 549 daily returns for 41 fixed sectors` | Q3의 입력으로 Q2가 출력한 폴더를 지정한다. |
| `Combined row count` 또는 복구 건수 오류 | 7일의 날짜·종목 코드 중복, 시범 및 일괄 복구 파일, [복구 일지의 날짜별 건수](data_quality_log.md#복구-일지)를 대조한다. |

분석 기준은 [정의 메모](research_definition_notes.md), 제외한 날과 복구 내역은 [자료 결함 처리 기록](data_quality_log.md), 재무제표 연구 실행법은 [재무제표 연구 안내](../code/q05_q09_financial/README.md)에 있다.
