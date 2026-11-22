# 저장소 운영 스크립트

저장소 루트에서 실행합니다. 상세 절차는 [팀 Git 운영](../docs/operations/team-github.md)을 따릅니다.

| 파일 | 역할 |
| --- | --- |
| `check_repository.py` | 네트워크 없이 문서 링크·지침 연결·사본 해시·Git 제외 규칙 확인 |
| `team-workflow.ps1` | Start / Publish / Complete로 작업 브랜치·PR·자동 병합 요청·병합 후 정리 |
| `check-main-protection.ps1` | CI 전용 App 인증으로 GitHub 보호 설정 조회. 누락·조회 실패 시 자동 병합 차단 |
| `wait-protection-check.ps1` | Write 권한으로 현재 HEAD의 main-protection 검사 결과만 조회 |
| `test-team-workflow.ps1` | 임시 로컬 Git 저장소와 GitHub 모의 응답으로 협업 흐름 검증 |
| `benchmark_dashboard.py` | 루프백의 분기·인구 API 응답 검증과 준비 요청 제외 지연·오류율 기준 측정. DB 쓰기·원천 수집 없음 |
| `load_living_population_2025.py` | 서버의 2025년 생활인구 원본 ZIP을 `living_file.kind`에 따라 내국인·외국인 테이블에 초기 적재. [서버 운영](../docs/operations/project-server.md#2025년-생활인구-원본-적재) |
| `load_early_closure.py` | 해시를 확인한 조기 폐업 분석 입력에서 팀 PostgreSQL 적재용 트랜잭션 생성. [서버 운영](../docs/operations/project-server.md#조기-폐업-분석-자료-초기-적재) |
| `load_dong_boundaries.py` | 공식 행정동 영역 ZIP의 해시·좌표계·도형·코드를 확인해 팀 PostgreSQL 적재용 트랜잭션 생성. [서버 운영](../docs/operations/project-server.md#행정동-경계-적재와-공통-자료-조회) |
| `prepare_dong_boundaries.py` | 해시를 검증한 서울시 참고 경계를 행정동 비교용 WGS84 GeoJSON으로 변환. [실행 안내](../docs/operations/development.md#행정동-비교-검증-화면) |
| `load_dong_codes.py` | 서울시 월별 행정동 코드 원본의 해시·월·코드를 확인해 서울 자료 적재용 트랜잭션 생성. [서버 운영](../docs/operations/project-server.md#월별-행정동-코드-조회와-적재) |
| `refresh_dong_population.py` | 행정동 생활인구(250m) Open API의 새 관측일을 검사하고 기존 이력에 하루씩 추가. [서버 운영](../docs/operations/project-server.md#행정동-생활인구-일별-갱신) |
| `refresh_dong_industry.py` | 서울시 매출·점포 Open API의 다음 공통 분기를 검증해 원천과 조회 지표를 함께 추가. [서버 운영](../docs/operations/project-server.md#행정동-분기-업종-통계-자동-갱신) |

협업 테스트는 시스템 임시 폴더에 고유한 Git 저장소를 만들며 진단을 위해 경로를 출력하고 보관합니다. GitHub에는 쓰지 않습니다. 실제 Publish·Complete는 원격 쓰기 작업이므로 요청 범위와 운영 활성화 상태를 먼저 확인합니다.

`collect_public_samples.py`는 서울시 공개 샘플 키만 사용해 매출·점포·인구 응답을 별도 실행 디렉터리에 저장합니다. 실제 인증키 입력과 운영 수집은 지원하지 않습니다. 실행과 한계는 [개발 환경](../docs/operations/development.md)을 따릅니다.

`collect_authenticated_sample.py`는 실제 키를 숨김 입력받아 원천별 소량 응답을 확인하는 명령입니다. 서울시의 HTTP 전송 위험을 확인해야 실행되며, 수집 파이프라인이나 전체 데이터 검증을 대신하지 않습니다.

`probe_quarter_samples.py`는 두 상권·두 분기의 커피 업종 표본 존재를 제한된 페이지로 확인합니다. 한도 도달 시 미확인으로 표시하며 전체 분기 수집이나 중복 부재 증명이 아닙니다. 실행 조건은 [개발 환경](../docs/operations/development.md)에 있습니다.

`collect_population_snapshot.py`는 `POI009` 한 장소의 인구를 제한된 재시도로 수집합니다. `run_population_loop.py`는 반복 수집하며 DB 세션 잠금과 이력을 이용해 중복 실행·재적재를 제어합니다. 실제 장시간 운영과 물리적으로 다른 PC에서의 인계는 미검증입니다. 수동 실행은 [개발 환경](../docs/operations/development.md), 운영 실행은 [서버 운영](../docs/operations/project-server.md#d13-정각-인구-수집)을 따릅니다.

`prepare_dashboard_boundaries.py`는 서울시 공개 SHP ZIP에서 지정한 두 상권을 검증하고 대시보드용 WGS84 GeoJSON을 만듭니다. [상권 경계 준비](../docs/operations/development.md#상권-경계-준비)를 따릅니다.

`collect_store_list.py`는 공단의 상가업소 응답을 받아 두 상권의 검증한 참고 경계에 각각 대조합니다. [D12 실행과 확인](../docs/operations/development.md#d12-가게-목록-수집과-조회)을 따릅니다.

macOS 수집기는 실행 권한 유무와 관계없이 `sh gradlew`로 적재를 실행합니다. 로컬 중지·재개·장애 확인과 측정 조건은 [대시보드 운영 안내](../docs/operations/dashboard-handoff.md)를 따릅니다.
