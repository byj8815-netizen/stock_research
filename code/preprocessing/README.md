# 전처리와 공통 입력

학교 서버의 원본 HTML을 읽어 1차 발표에 사용할 시세와 종목 정보를 준비한 코드다. 아래 순서로 각 단계의 입력과 산출물을 확인할 수 있다. 실행 명령은 [실행 안내](../../docs/run_market_research.md)에 정리했다.

| 단계 | 코드 위치 | 입력과 산출물 |
|---|---|---|
| 원본 파일 목록과 거래일 점검 | 서버의 초기 스크립트, 아래 목록 참조 | 날짜별 폴더와 종목별 HTML의 수집 범위를 조사하고, 수집 날짜와 실제 시세 날짜를 대조했다. |
| 종목 범위 검토 | [universe](universe) | 종목 유형·상장 이력의 검토 결과를 합쳐 종목 마스터를 만든다. |
| 업종 정보 추출 및 연결 | [sectors](sectors) | HTML의 업종 표기를 확인하고 종목코드별 업종 연결표를 만든다. |
| HTML 내부 구조와 시세 검증 | [quote_validation](quote_validation) | HTML에서 종가·거래량·시세 기준일을 읽는 규칙을 점검하고, 무거래와 가격 단절을 처리하는 기준을 검증한다. |
| 일별 시세 만들기 | [panel/stock_full_volume_research.py](panel/stock_full_volume_research.py) | 원본 HTML과 종목 마스터를 읽어 `daily_shards/`와 수집 품질표를 만든다. 당시 거래량 기초 분석도 함께 실행했다. |
| 부분 수집 진단 및 KRX 복구 | [recovery](recovery) | 일별 시세와 HTML을 대조한다. 2024-11-22를 먼저 검증하고, 나머지 6일을 복구해 `recovered_7days.csv`로 합친다. |
| 복구본에 공통 분석 입력 생성 | [panel/rerun_volume_with_recovery.py](panel/rerun_volume_with_recovery.py) | 기존 결과와 KRX 복구본으로 재계산하고, Q2와 Q4가 읽는 `krx_volume/`을 만든다. |

## 학교 서버에서 확보할 초기 원본 코드

이 목록은 당시 서버에서 확인한 파일명이다. 아래 파일은 현재 저장소에 없으며 학교 서버에서 원본을 확보해야 한다.

- 파일 목록과 수집 범위 · `build_stock_inventory.py`, `build_stock_inventory_v2.py`, `visualize_stock_inventory.py`, `visualize_stock_inventory_v2.py`
- 거래일 확인 · `check_trading_dates.py`, `prepare_trading_dates.py`, `visualize_trading_date_check.py`
- 종목 유형 초기 검증 · `step08_classify_instruments.py`, `step08b_official_reconciliation.py`, `step08c_cross_validate.py`

결측 복구 건수와 제외 기준은 [자료 결함 처리 기록](../../docs/data_quality_log.md)에 있다. Q1의 두 기준일 KRX 시가총액은 별도 입력이며, Q3은 Q2가 만든 업종별 일간 수익률을 사용한다.
