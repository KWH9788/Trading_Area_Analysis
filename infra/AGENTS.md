# Infra 작업 지침

## Module Context

[루트 지침](../AGENTS.md)과 [아키텍처](../docs/architecture/overview.md)를 따르며 DB·캐시·실행·배포 환경을 담당한다.

## Tech Stack & Constraints

로컬 PostgreSQL과 팀 서버를 Docker Compose로 구성한다. 운영 구성과 확인 결과는 [서버 운영](../docs/operations/project-server.md)에 있다. PostGIS·Redis 채택은 [시스템 구현 로드맵의 검토 항목](../docs/planning/system-roadmap.md#계획서-기술의-채택-검토)을 따른다.

## Implementation Patterns

- 비밀값·로컬 절대 경로를 공통 설정에 고정하지 않는다.
- 데이터 볼륨, 백업·복구, 이력 보존·현재값 만료 기준은 실제 요구와 원천 조건에 맞춰 정한다.
- 실제 확인한 버전과 시작·종료·로그·복구 명령을 운영 문서에 기록한다.

## Testing Strategy

설정 검증과 실제 연결·재시작·데이터 보존·복구 검증을 구분한다. 인덱스·캐시 도입만으로 성능을 보장하지 않고 측정 조건과 결과를 기록한다.

## 폴더 구성과 구현 상태

`compose.yaml`과 `schema.sql`은 로컬 초기 DB와 수집 실행 이력 테이블을 준비합니다. 실행·재실행 방법과 제약은 [개발 환경](../docs/operations/development.md)에 있습니다. 팀 서버의 백업을 별도 DB에 복원한 결과는 [서버 배포 기록](../docs/implementation/2026-11-20-project-server.md)에 있습니다.

`store_schema.sql`은 원천 가게 번호와 서울시 참고 경계로 만든 가게 목록 및 마지막 성공 실행을 연결합니다. 팀 서버의 기존 볼륨은 [서버 운영](../docs/operations/project-server.md#d12-가게-목록-배포-준비)의 마이그레이션 절차를 따릅니다.

운영 데이터 갱신은 [생활인구 일별 갱신](../docs/operations/project-server.md#행정동-생활인구-일별-갱신)과 [분기 업종 통계 자동 갱신](../docs/operations/project-server.md#행정동-분기-업종-통계-자동-갱신)을 따릅니다. `server/compose.hourly.yaml`은 [운영을 종료한 수집 서비스](../docs/operations/project-server.md#d13-정각-인구-수집)의 설정입니다.

`server/compose.dong-population.yaml`과 `server/dong_population_refresh.sql`은 행정동 생활인구 최신분을 기존 테이블에 이어 적재할 서비스와 DB 키·권한을 정의합니다. [실행과 검증](../docs/operations/project-server.md#행정동-생활인구-일별-갱신)을 따릅니다.

`server/dong_industry_stats.sql`은 행정동 분기 업종 통계와 표시 설정을 적재합니다. [팀 서버 적재와 읽기 계정 대조](../docs/operations/project-server.md#행정동-분기-업종-통계-적재)를 따릅니다.

`server/compose.dong-industry.yaml`과 `server/dong_industry_refresh.sql`은 다음 분기를 자동 수집할 서비스, 원천 유일 키와 적재 권한을 정의합니다. [분기 자동 갱신 운영](../docs/operations/project-server.md#행정동-분기-업종-통계-자동-갱신)을 따릅니다.

`server/compose.demo.yaml`은 졸업작품 시연 대시보드의 실행 파일과 참고 경계 경로를 지정합니다. [시연 배포와 복구](../docs/operations/project-server.md#졸업작품-시연-배포)를 따릅니다.

`server/compose.public-demo.yaml`과 `server/public-demo/`는 시연 화면에 한정된 만료형 HTTPS 터널을 구성합니다. [외부 시연 링크](../docs/operations/project-server.md#외부-시연-링크)의 공개 범위와 종료 절차를 따릅니다.
