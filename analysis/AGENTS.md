# Analysis 작업 지침

## Module Context

[루트 지침](../AGENTS.md), [분석 로드맵](../docs/planning/analysis-roadmap.md), [분석 스토리](../docs/planning/analysis-story.md), [데이터 명세](../docs/api/data-contract.md)를 확인한다.

2025년 서울 전체의 추정매출·점포·행정동별 생활인구에 쓰는 테이블과 뷰는 [2025년 상권 분석에 사용할 서버 자료](../docs/analysis/2025-server-inputs.md)를 확인한다. 조기 폐업 노트북의 기본 입력은 팀 DB다. 보관 원본 검산은 [로컬 원본 실행 절차](../docs/operations/development.md#로컬-원본으로-재현)를 따른다. [조기 폐업 DB 조회](../docs/operations/project-server.md#조기-폐업-분석-자료-조회)

## Tech Stack & Constraints

Python 기준 버전은 `.python-version`, 직접 의존성은 `requirements.txt`를 따른다. 상세 준비는 [개발 환경](../docs/operations/development.md)에 있다.

## Implementation Patterns

- 질문·분석 단위·기간·변수·분모·제외 기준을 기록하고 탐색과 가설 검증을 구분한다.
- 서로 다른 기간·공간 단위를 검증 없이 결합하지 않는다. 매핑과 경계 버전을 기록한다.
- 입력 버전, 전처리, 실행 환경과 해당 시 난수 시드를 기록한다.
- 원본·정제 데이터는 `data/`, 생성 결과는 `workspace/`에 둔다. 노트북 커밋 전에 출력의 원본 데이터·비밀정보·생성물을 제거한다.

## Testing Strategy

합성 표본으로 계산·분모·결측·중복 처리를 검증한다. 실제 데이터 품질은 `evals/`에서 평가하고 표본 수와 한계를 기록한다. 상관관계를 인과관계로 보고하지 않는다.

## 폴더 구성과 구현 상태

[시작 노트북](notebooks/start_eda.ipynb)은 D4에서 고정한 분기 표본과 인구 관측을 각각 로딩합니다. 실데이터 준비와 실행은 [개발 환경](../docs/operations/development.md#분석용-python-windows-powershell)을 따릅니다.

[D11 비교 노트북](notebooks/d11_comparison.ipynb)은 D7 연간 ZIP의 검증된 두 상권·네 분기를 읽어 매출·거래·점포 구성을 비교합니다. 재사용 계산은 `src/d11_comparison.py`, 검사는 `tests/test_d11_comparison.py`에 있습니다. [실행·재현](../docs/operations/d11-analysis.md)과 [관찰 결과·해석 한계](../docs/analysis/2025-coffee-comparison.md)를 따릅니다. D4 입력과 섞거나 점포당 매출·미검증 인구 결합을 추가하지 않습니다.

[2025년 서버 자료 집계 SQL](src/seoul_2025.sql)은 같은 업종의 골목상권 분포와 행정동 생활인구의 평일·주말 시간대를 분석합니다. [분석 결과와 지표](../docs/analysis/2025-server-results.md), [서버 실행·재현](../docs/operations/project-server.md#2025년-통계분석-재현)을 따릅니다.

[커피·음료 매출 요인 SQL](src/coffee_sales_factors.sql)은 전체 점포 수와 프랜차이즈 비중 변화가 다음 분기 매출 변화에 앞서는지 탐색합니다. [분석 단위와 해석 한계](../docs/analysis/2025-coffee-sales-factors.md), [실행·재현](../docs/operations/project-server.md#2025년-커피음료-매출-요인-탐색)을 따릅니다.

| 위치 | 역할 |
| --- | --- |
| `notebooks/` | 질문·탐색·시각화 과정 |
| `src/` | 재사용 가능한 전처리와 지표 계산 |
| `tests/` | 계산·결측 처리·재현성 검증 |

분석 보고서에 사용할 작업은 [분석 로드맵의 개별 작업 완료 기준](../docs/planning/analysis-roadmap.md#개별-분석-작업의-완료-기준)을 따른다. 그림을 재생성하는 코드는 분석 코드에, 생성한 그림은 로컬 작업 결과에 보관한다.

[커피·음료 매출 요인 실습 노트북](notebooks/coffee_sales_factors.ipynb)은 서버에서 추출한 분석표로 조건 변경과 검산을 수행한다. [실행 안내](../docs/operations/project-server.md#실습-노트북-실행)를 따른다.

[다년 인과 검증 자료 점검 노트북](notebooks/coffee_causal_readiness.ipynb)은 2023~2025년 공개 ZIP을 검증하고 선택한 기간·후보 범위의 공동 관측을 집계한다. [실행 방법](../docs/operations/development.md#다년-커피음료-인과-검증-자료-점검), [결과와 인과 추정 조건](../docs/analysis/coffee-causal-readiness.md)을 따른다.

[상권 경계와 기간 대조 노트북](notebooks/coffee_boundary_audit.ipynb)은 PDF 상권 목록·공개 좌표 ZIP과 분기 관측을 대조해 그래프와 후보표를 만든다. [실행 방법](../docs/operations/development.md#커피음료-상권-경계와-기간-대조), [공간·집계 판정 범위](../docs/analysis/coffee-boundary-audit.md)를 따른다.

[지표 후보 탐색](notebooks/coffee_indicator_screening.ipynb)과 [선별 실습](notebooks/coffee_indicator_selection.ipynb)은 2024~2025년 분기 원본으로 공통 표본을 구성하고, 2025년 생활인구는 행정동 단위에서 분포를 확인한다. [재현 방법](../docs/operations/development.md#커피음료-매출-지표-후보-탐색)과 [후보별 판정·한계](../docs/analysis/coffee-indicator-screening.md)를 따른다.

[방문 수요와 접근성 자료 점검](notebooks/coffee_demand_access.ipynb)은 길단위인구·집객시설 CSV의 키와 관측 범위를 매출 자료 및 상권 목록 v4와 대조한다. 매출 금액 비교에 필요한 분기 적용 경계와 자료 공개 이력은 [자료 점검 보고서](../docs/analysis/coffee-demand-access.md)에 기록한다. [입력 준비와 재현](../docs/operations/development.md#커피음료-방문-수요와-접근성-자료-점검)

[타 업종 거래 지표 탐색](notebooks/coffee_sector_demand_screening.ipynb)과 [후보군 선별](notebooks/coffee_candidate_selection.ipynb)은 같은 추정매출 원본에서 네 가지 거래 지표의 관측과 관련성을 비교한다. [후보별 판정과 다음 조건](../docs/analysis/coffee-candidate-selection.md) · [입력 준비와 재현](../docs/operations/development.md#커피음료-매출-후보군-선별)

[상권콕 1단계 실습](notebooks/coffee_location_scope.ipynb)은 분기별 원천 필드와 v4 상권 목록·참고 도형을 대조하고 지표별 표시 가능 수와 제외 사유를 계산한다. [비교 명세와 가설](../docs/planning/coffee-location-scope.md) · [입력 준비와 재현](../docs/operations/development.md#상권콕-1단계-후보지-비교-실습)

[상권콕 2단계 실습](notebooks/coffee_sales_closure_validation.ipynb)은 같은 분기의 추정매출·공표 폐업률 산점도와 지역·분모 변화에 따른 표본을 재현한다. 공개 인허가 표본과 후속 기간은 추적 가능 범위 확인에 쓴다. [검증 결과와 지표 판정](../docs/analysis/coffee-sales-closure-validation.md) · [입력 준비와 재현](../docs/operations/development.md#상권콕-2단계-매출과-폐업률-검증)

[12개월 영업 지속 자료 점검 실습](notebooks/coffee_survival_readiness.ipynb)은 2022~2025년 매출·점포 관측 범위를 상권 유형별로 대조하고, 판단일과 개업 기간에 따른 12개월 추적 범위를 계산한다. [입력 준비와 재현](../docs/operations/development.md#상권콕-12개월-영업-지속-자료-점검) · [자료 점검 결과](../docs/analysis/coffee-survival-readiness.md)

[꾸준한 수요 첫 검증 자료 점검](notebooks/steady_demand_readiness.ipynb)은 선정 기간의 행정동 자료를 지표별로 검산하고 파일의 공개 시점 근거 및 실시간 인구 표본 필드를 대조한다. [자료 준비와 실행](../docs/operations/development.md#꾸준한-수요-첫-검증-자료-준비) · [예행 조건](../docs/analysis/steady-demand-readiness.md)

[꾸준한 수요 지표 예행](notebooks/steady_demand_pilot.ipynb)은 2024년의 선정 자료로 순위와 후보를 정하고 2025년 네 분기의 거래로 지표별 선별 결과를 비교한다. [실행 방법](../docs/operations/development.md#꾸준한-수요-지표-예행-검증) · [검증 결과](../docs/analysis/steady-demand-pilot.md)

[거래 중간권 탐색](notebooks/steady_demand_middle_band.ipynb)은 같은 평가 자료에서 중간권 후보의 선별 결과와 거래 규모가 비슷한 구간의 지표별 충족률을 대조한다. [실행 방법](../docs/operations/development.md#꾸준한-수요-거래-중간권-탐색) · [탐색 결과](../docs/analysis/steady-demand-middle-band.md)

[신규 가게 개업 전후 자료 점검](notebooks/new_store_data_readiness.ipynb)은 공개 인허가 표본과 주변 지표의 관측 범위를 확인한다. [입력 준비와 실행](../docs/operations/development.md#신규-가게의-개업-전후-자료-연결-점검) · [자료 점검 결과](../docs/analysis/new-store-data-readiness.md)

[서울 커피숍 조기 폐업 분석](notebooks/coffee_early_closure.ipynb)은 인허가일과 폐업일을 추적하고 개업 전 동종 업종 지표를 대조한다. [입력 준비와 재현](../docs/operations/development.md#서울-커피숍-조기-폐업-분석) · [결과와 해석 범위](../docs/analysis/coffee-early-closure.md)

[행정동 두 흐름 노트북](notebooks/dong_flow_exploration.ipynb)은 분기 업종 후보와 공통 8주 생활인구 후보의 관측 범위를 탐색한다. 계산과 읽기 전용 추출은 `src/dong_flow.py`와 같은 위치의 SQL에, 합성 테스트는 `tests/test_dong_flow.py`에 둔다. [입력 준비와 실행](../docs/operations/development.md#행정동-두-흐름-탐색) · [채택 결정 전 후보 근거](../docs/analysis/dong-flow-exploration.md)

채택한 분기 업종 통계의 산식과 개발 조회 방법은 [행정동 상세의 분기 업종 통계량](../docs/analysis/dong-industry-stats.md)에 있다. [팀 DB 대조와 합성 검증](../docs/operations/project-server.md#행정동-분기-업종-통계-적재)을 따른다.
