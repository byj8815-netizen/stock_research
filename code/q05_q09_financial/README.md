# 2차 발표 · 제약업종의 재무제표와 주가

서버 업종 연결표에서 `제약`으로 분류한 158종목과 별도로 선정한 20종목을 분석했다. 주가 분석 기간은 2024-03-27~2026-09-02다. 표에는 2차 발표의 연구 번호를 썼다. [2차 발표자료](https://byj8815-netizen.github.io/stock_research/docs/presentations/second_presentation_pharma_financials.html)

| 연구 | 주요 계산 코드 | 표본 점검과 보완 |
|---|---|---|
| 1. 영업이익률과 수익률 | [제약업종 분기 이익률](pharma_analysis/analyze_pharma_sector_margins.py), [검증 반영 재집계](pharma_analysis/recalculate_margin_summary.py), [20종목 분기 이익률](pharma_analysis/analyze_pharma20_q1_quarterly.py) | [이익률 상승·하락 요약](pharma_analysis/summarize_pharma20_margin_direction.py), [시장 수익률 대조](pharma_analysis/compare_pharma20_market_returns.py) |
| 2. 실적 발표 뒤 주가 반응 | [공식 공개일 기준 전후 수익률과 상회·하회 비교](pharma_analysis/analyze_pharma20_official_events.py) | [KIND 공시 조회](pharma_analysis/q2_collect_kind.py), [DART 원문 확인](pharma_analysis/q2_read_dart_documents.py), [서버에서 직전 추정치 재검색](pharma_analysis/find_q2_missing_estimates.py), [재검색 결과 반영](pharma_analysis/add_q2_recovered_estimates.py) |
| 3. 종목별 추정 오차 | [오차 분포, 발표 전 추정치 수정, 오차 방향](pharma_analysis/analyze_pharma20_forecasts.py) | [네이버 리서치 추정치 대조](pharma_analysis/audit_pharma20_naver_recovery.py) |
| 4. 부채비율과 변동성 | [서버 부채비율 기준](pharma_analysis/analyze_pharma20_debt.py), [공시로 검증한 값 반영](pharma_analysis/analyze_pharma_sector_debt_verified.py) | [누락된 부채비율 재검색](pharma_analysis/audit_pharma20_debt_gaps.py) |
| 5. 저PBR 종목의 이후 성과 | [저PBR 비중, ROE 부호별 수익률, 저PBR 해소 여부](pharma_analysis/analyze_pharma20_low_pbr.py) | [공시 계정과 시세 패널 읽기](pharma_analysis/analyze_public_financials.py) |

## 데이터 준비

1. [HTML 표본 점검](audit_financial_html.py)으로 재무 항목과 추정치가 저장됐는지 확인하고 [일별 재무자료 추출](extract_financial_history.py)로 `daily_financial/`을 만든다. 필요하면 [제약업종 재무자료](pharma_analysis/export_pharma_financial_history.py) 또는 [선정 20종목 재무자료](pharma_analysis/export_pharma20_financial_history.py)만 별도로 내보낸다.
2. [업종 연결표](../../data/processed/repro_data/volume_report_sectors.csv), 검증한 20종목 공개일 `pharma20_earnings_public_dates.csv`, [DART 공시 조회](pharma_analysis/collect_pharma_sector_disclosures.ps1) 결과 `pharma_sector_dart_disclosures.csv`를 `pharma_analysis/`에 준비한다. [공개일 달력](pharma_analysis/prepare_pharma_sector_calendar.py) 작성 후 잠정실적 후보를 [공시 원문](pharma_analysis/verify_pharma_sector_preliminary.ps1)과 대조하고, 검토 결과 `pharma_sector_preliminary_verified.csv`를 준비해 달력을 다시 만든다.
3. 1~4번 연구에는 복구된 일별 주가 패널, 재무 스냅샷, 시장 비교 수익률을 연결한다. 각 실행 파일의 `--help`에 입력 경로와 기본값이 나온다. `--calendar`에는 제약업종 또는 선정 20종목의 공개일 달력을 지정한다. 2·4번에서 제약업종 전체를 실행할 때는 `--expected-stocks 158`을 지정한다.

## 실행과 결과 확인

- [제약업종 일괄 실행](pharma_analysis/run_pharma_sector.py)은 1~4번 연구의 기본 결과와 실행 로그를 모은다. 발표에 반영한 보완 작업은 아래 입력을 적용해 별도로 실행한다.
- **연구 1**의 재집계 코드는 `margin_events.csv`, 검증한 시세 `pharma_sector_margin_price_recovered_windows.csv`, 직전 분기 이익률 검토 `pharma_sector_margin_gap_review.csv`를 읽는다. 새 결과 폴더에 종목·분기별 자료와 전체 집계표를 저장한다.
- **연구 2~3**은 재무 스냅샷의 발표 전 추정치를 공시 실제값과 연결한다. 개별 공시·IR 확인으로 수정한 공개일은 달력 입력에 반영한다. 증권사 자료에서 별도로 찾은 값은 동일 분기와 회계 기준이 확인된 경우에만 비교에 쓸 수 있다.
- **연구 4**의 공시 검증 버전은 `--gap-audit`에 `pharma_sector_debt_recovery_verified.csv` 또는 후속 검증본을 지정한다. 급락일 수가 부족한 분기의 제외 사유는 결과 기록에서 확인할 수 있다.
- **연구 5**는 분석 폴더의 `dart_research_data/`에 연간 공시 ZIP과 2026년 반기 재무상태표 ZIP을, Windows `Downloads/`에 `krx_20240327.csv`, `krx_20260902.csv`, `volume_price_lead_lag.html`을 사용한다. 공식 공시 목록은 `--disclosures`, 종목 범위는 `--calendar`로 전달한다. 저장소 루트에서 PowerShell의 `$env:PYTHONPATH = (Resolve-Path code/market_cap_analysis).Path`를 설정하면 공통 KRX CSV 판독 코드를 불러올 수 있다.

초기에 범위와 방법을 확인했던 [서버 업종 분석](pharma_analysis/analyze_original_sector_financials.py), [20종목 이익률 분석](pharma_analysis/analyze_pharma20_q1.py), [실적 표 변경일 기준 분석](pharma_analysis/analyze_pharma20_q2.py), [공개 자료 기반 비교](pharma_analysis/analyze_pharma_financials.py)도 보관했다.

학교 서버 원본과 수작업으로 검증한 공시·시세 대조표는 실행 입력으로 별도 준비해야 한다. 공개일과 추정치의 출처 및 회계 기준은 최종 집계 전에 원문에서 확인했다.
