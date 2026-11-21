# Backend 작업 지침

## Module Context

[루트 지침](../AGENTS.md)을 따르며 수집·정제·저장·조회 API를 담당한다.

## Tech Stack & Constraints

Java 21·Spring Boot 4.0.9·Gradle을 사용하며, 데이터 적재와 조회는 JDBC로 PostgreSQL에 연결한다. 계획서 기술의 채택 검토는 [시스템 구현 로드맵](../docs/planning/system-roadmap.md#계획서-기술의-채택-검토)을 따른다. [아키텍처](../docs/architecture/overview.md), [데이터 명세](../docs/api/data-contract.md), [개발 환경](../docs/operations/development.md)을 확인한다.

## Implementation Patterns

- 원본 키·기준 기간·관측 시각·수집 시각을 보존한다. 시간대와 단위를 명시한다.
- 재수집 중복 방지, 타임아웃, 제한된 재시도, 호출량 제한, 부분 실패를 설계한다.
- 현재값 캐시와 인구 관측 이력을 구분한다. 실패 시 이전 값의 관측 시각과 상태를 유지한다.
- 장소·상권 매핑 근거와 버전을 관리하고 미매칭·다대다 관계를 숨기지 않는다.

## Testing Strategy

[엔지니어링 목표](../docs/architecture/overview.md)의 호출 예산·재시작·장애 격리·성능 측정을 구현별 검증에 연결한다. 기술 선택 이유, 비교 조건과 측정 결과를 구현 기록에 남긴다.

변환·계산 단위 검사와 API·DB 연동 검사를 구분한다. 누락 필드, 빈 응답, 중복 적재, 호출 제한, 재실행 및 오래된 현재값을 확인한다. 실제 명령은 구현 후 운영 문서에 기록한다.

## 폴더 구성과 구현 상태

`src/`에는 수집 실행 이력, 분기·인구 적재와 대시보드 조회 API가 있습니다. 가게 목록 조회는 최근 완료한 목록과 최신 수집 시도 상태를 함께 반환합니다. 기존 적재 명령은 기본 실행으로 사용하며 조회 서버는 `dashboard` 프로필로 시작합니다. [API 명세](../docs/api/dashboard-api.md) · [행정동 비교 검증 API](../docs/api/dashboard-api.md#행정동-비교-검증-api)
