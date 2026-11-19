# 상권 대시보드 조회 API

로컬과 팀 서버에서 Spring Boot의 `dashboard` 프로필로 제공한다. 대시보드와 API는 같은 출처에서 동작하고, 조회 중 서울시 API를 호출하지 않는다. [실행 방법](../operations/development.md#d8d9-api와-대시보드)

## 분기 비교

`GET /api/comparison?quarter=20254&industry=CS100010&area=3110002&area=3110003`

분기는 5자리 연도·분기 코드, 업종은 영문 대문자 2자리와 숫자 6자리, 상권은 숫자 7자리다. 상권은 중복 없이 한 곳 또는 두 곳을 요청할 수 있다. 각 상권의 응답은 요청 순서로 반환한다. 이 버전의 실제 데이터 범위와 단위는 [비교 명세](../planning/comparison-scope.md)에 있다.

응답에는 `status`, `inputVersion`, `quarter`, `industryCode`, `candidates`가 있다. 후보마다 `areaCode`, `status`, `salesStatus`, `storesStatus`가 있다. `sales`는 `amountWon`(원), `transactions`(건), `collectedAt`을 반환하고, `stores`는 `total`, `general`, `franchise`(개), `collectedAt`을 반환한다. 수집 시각은 원본 ZIP 다운로드 완료 시각으로 UTC ISO 8601이다.

`ok`는 모든 지표가 있음, `partial`은 일부 결측, `missing`은 지표가 전부 결측이다. 원천 행이 없으면 해당 객체는 null이고, 행에 일부 지표만 비었으면 해당 필드가 null이다. 실제 0은 0으로 반환한다. 이 세 상태는 HTTP 200이다.

## 인구 현황

`GET /api/population?place=POI009`

장소 코드는 `POI`와 숫자 3자리다. `observation`의 `observedAt`, `min`, `max`는 최신 관측의 UTC 시각과 추정 인구 범위(명)다. `latestImportedResponse`의 `collectedAt`, `timeBasis`는 DB에 마지막으로 적재된 응답의 수집 시각과 시간 산정 기준이다. 관측과 적재 응답이 없으면 해당 객체는 각각 null이다.

`status`는 `within_window`(관측 후 60분 이내), `stale`(60분 초과), `future_time`(미래 관측), `missing`(관측 없음)이다. `ageSeconds`와 프로젝트의 잠정 유효 기준 `maxAgeSeconds`(3,600초)를 함께 반환한다. 이 네 상태는 HTTP 200이다. 수집이 새로 실행된 시각을 보장하지 않으며, 비교 대상 통계 상권과 연결하지 않는다.

## 경계와 오류

- `GET /api/boundaries`는 준비된 두 상권의 WGS84 GeoJSON을 반환한다. 파일을 준비하지 않았으면 HTTP 404다. 공개 경계는 위치 참고용이다. [공간 검증 기록](../implementation/2026-11-19-d8-d9-dashboard.md)
- 필터 오류 또는 필수 값 누락은 HTTP 400 `invalid_filter`다. 조회 DB 오류는 HTTP 503 `database_unavailable`, 저장 JSON 구문 오류는 HTTP 500 `stored_data_error`다.

DB 오류에는 연결 획득·트랜잭션 시작·끊긴 연결의 롤백 실패가 포함된다. `dashboard` 프로필의 연결 획득 대기는 2초이며 전체 HTTP·SQL 실행 시간의 상한은 아니다. 복구·중지·재개와 실측 범위는 [운영 안내](../operations/dashboard-handoff.md)를 따른다.
