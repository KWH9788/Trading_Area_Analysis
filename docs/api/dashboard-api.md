# 상권 대시보드 조회 API

로컬과 팀 서버에서 Spring Boot의 `dashboard` 프로필로 제공한다. 대시보드와 API는 같은 출처에서 동작하고, 조회 중 서울시 API를 호출하지 않는다. [실행 방법](../operations/development.md#d8d9-api와-대시보드)

## 분기 비교

`GET /api/comparison?quarter=20254&industry=CS100010&area=3110002&area=3110003`

분기는 5자리 연도·분기 코드, 업종은 영문 대문자 2자리와 숫자 6자리, 상권은 숫자 7자리다. 상권은 중복 없이 한 곳 또는 두 곳을 요청할 수 있다. 각 상권의 응답은 요청 순서로 반환한다. 이 버전의 실제 데이터 범위와 단위는 [비교 명세](../planning/comparison-scope.md)에 있다.

응답에는 `status`, `inputVersion`, `quarter`, `industryCode`, `candidates`가 있다. 후보마다 `areaCode`, `status`, `salesStatus`, `storesStatus`가 있다. `sales`는 `amountWon`(원), `transactions`(건), `collectedAt`을 반환하고, `stores`는 `total`, `general`, `franchise`(개), `collectedAt`을 반환한다. 수집 시각은 원본 ZIP 다운로드 완료 시각으로 UTC ISO 8601이다.

`ok`는 모든 지표가 있음, `partial`은 일부 결측, `missing`은 지표가 전부 결측이다. 원천 행이 없으면 해당 객체는 null이고, 행에 일부 지표만 비었으면 해당 필드가 null이다. 실제 0은 0으로 반환한다. 이 세 상태는 HTTP 200이다.

## 인구 현황

첫 대시보드의 보관 이력 조회용이다. 팀 서버의 정기 수집은 2026-11-22에 종료했다. [서버 운영 기록](../operations/project-server.md#d13-정각-인구-수집)

`GET /api/population?place=POI009`

장소 코드는 `POI`와 숫자 3자리다. `observation`의 `observedAt`, `min`, `max`는 최신 관측의 UTC 시각과 추정 인구 범위(명)다. `latestImportedResponse`의 `collectedAt`, `timeBasis`는 DB에 마지막으로 적재된 응답의 수집 시각과 시간 산정 기준이다. 관측과 적재 응답이 없으면 해당 객체는 각각 null이다.

`status`는 `within_window`(관측 후 60분 이내), `stale`(60분 초과), `future_time`(미래 관측), `missing`(관측 없음)이다. `ageSeconds`와 프로젝트의 잠정 유효 기준 `maxAgeSeconds`(3,600초)를 함께 반환한다. 이 네 상태는 HTTP 200이다. 수집이 새로 실행된 시각을 보장하지 않으며, 비교 대상 통계 상권과 연결하지 않는다.

## 상권별 가게 목록

`GET /api/stores?area=3110002`

대상은 `3110002`(독립문역 1번)와 `3110003`(세검정초등학교)다. 공단 상가업소번호 `businessId`, 상호, 지점명, 공단 업종 코드·이름, 도로명주소와 WGS84 경도·위도를 반환한다. 서울시 분기 통계 업종 코드와 공단 업종 코드는 별도다.

`snapshot`에는 마지막 성공 실행 ID, 수집 시각(UTC), 원천이 제공한 기준년월(없으면 null), 사용한 GeoJSON SHA-256, 사각형 원천 건수, 좌표 미확인·경계 밖·저장 건수를 담는다. `latestAttempt`는 최근 수집 시도의 상태·시각·실패 분류이며 정상 목록보다 최신일 수 있다. 수집 실패나 중단 동안에도 마지막 성공 목록을 조회할 수 있다. `missing`은 성공 목록이 없음, `empty`는 좌표 미확인 없이 경계 안 가게 0건, `partial`은 좌표를 확인할 수 없는 원천 행이 있음, `ok`는 그 외 정상 목록이다. [데이터 계약](data-contract.md#d12-상권별-가게-목록)

## 경계와 오류

- `GET /api/boundaries`는 준비된 두 상권의 WGS84 GeoJSON을 반환한다. 파일을 준비하지 않았으면 HTTP 404다. 공개 경계는 위치 참고용이다. [공간 검증 기록](../implementation/2026-11-19-d8-d9-dashboard.md)
- 필터 오류 또는 필수 값 누락은 HTTP 400 `invalid_filter`다. 조회 DB 오류는 HTTP 503 `database_unavailable`, 저장 JSON 구문 오류는 HTTP 500 `stored_data_error`다.

DB 오류에는 연결 획득·트랜잭션 시작·끊긴 연결의 롤백 실패가 포함된다. `dashboard` 프로필의 연결 획득 대기는 2초이며 전체 HTTP·SQL 실행 시간의 상한은 아니다. 복구·중지·재개와 실측 범위는 [운영 안내](../operations/dashboard-handoff.md)를 따른다.

## 행정동 비교 검증 API

대시보드 프로필의 `/api/dongs`는 팀 DB에 적재한 250m 기반 행정동별 내국인 생활인구와 분기 업종 참고 지표를 읽는다. 필터 오류는 HTTP 400과 `invalid_filter`, DB 오류는 HTTP 503과 `database_unavailable`로 응답한다.

| GET 경로 | 요청과 결과 |
| --- | --- |
| `/api/dongs/catalog` | 두 업종 자료의 최신 공통 분기 `quarter`, 유효한 전체 점포 수가 있는 업종 `industries`, 원천 연령 구간 `ages` |
| `/api/dongs/population` | `age=20,25&sex=female&weekday=6&start=14&end=17` 형식. 연령은 구간 시작 나이, 요일은 ISO 월=1~일=7, 성별은 `all`, `female`, `male`. 시작 포함·종료 제외, 최대 종료 24시 |
| `/api/dongs/industry` | `quarter=20262&industry=CS100010` 형식. 행정동별 전체 점포 수 `stores`(개)와 추정매출 `sales`(원). 값별 `null`은 누락 |
| `/api/dongs/industry-detail` | `industry=CS100010` 형식. 팀 DB의 표시 설정과 행정동별 분기 지표·백분위·최근 8분기 추세. 선택 인자 `quarter=20262`로 기준 분기를 고정할 수 있다. |
| `/api/dongs/boundaries` | 검증한 서울시 참고 경계의 WGS84 GeoJSON. Feature ID는 행정동 코드. 파일 누락 시 HTTP 404 |

인구 응답의 `periodStart`와 `periodEnd`는 양 끝을 포함한 56일이다. `ageDays`는 한국 시간 기준 최신 적재 관측일 후 경과 일수다. 최신 관측월 이하에서 가장 최근에 적재한 코드표를 사용하고 이름이 연결되지 않은 관측 코드는 코드로 제공한다. 최신 관측월의 코드표가 늦게 들어오면 직전 등록 이름이 반환될 수 있다.

유효일은 선택한 모든 시간에 대상 연령·성별과 내국인 합계가 수치로 관측된 날이다. 선택 교차 셀의 `*`는 결측으로 처리한다. 유효한 시간 평균을 일평균으로, 유효 일평균을 요일 평균으로, 선택 요일 평균을 같은 비중으로 합친다. `targetShare`는 같은 유효 관측에서 구한 타겟 평균을 내국인 생활인구 평균으로 나눈 비율(1은 100%)이며, 분모가 0이면 `null`이다.

`dongs`의 각 동에서 `status`는 `ok`, `insufficient_weekdays`, `missing` 중 하나다. 유효일 0개인 선택 요일이 있으면 전체 `targetMean`과 `targetShare`는 `null`이다. `weekdays`는 요일별 평균과 유효일 수·마지막 유효일을 포함한다. 전체 선택 조건에서 유효일이 0개인 경우에만 같은 원천의 공통 기간 이전 자료를 같은 조건으로 찾아, 요일별 가장 최근 유효 일평균을 `previous`에 날짜와 함께 반환한다. 실제 0은 수치 0으로 반환한다.

업종의 분기 값은 해당 행정동·업종의 전체 분기를 나타낸다. 고객층이나 영업 요일·시간 필터는 인구에 적용한다. `industry-detail`의 기본 기준은 선택 업종의 최신 **가공·적재 분기**다. 응답은 기준 분기를 포함한 연속 8분기 `quarters`(오래된 순), DB의 공개 설정을 표시 순서대로 담은 `items`(`key`, `name`, `unit`), 행정동별 `dongs`를 반환한다. 동별 `metrics`는 지표 키로 조회하며, 기준 분기 `value`, 같은 분기·업종에서 유효값이 있는 서울 행정동 내 `percentile`(0~100), `quarters`와 같은 순서의 `trend`를 담는다. 현재 개·폐업 건수와 점포 수는 `openings`, `closings`, `totalStores`다. 점포 수 10개 미만은 `smallDenominator`가 참이다.

누락된 분기·지표를 `null`로 유지한다. 실제 값과 백분위의 0은 수치로 반환한다. 기준 분기를 생략한 경우 해당 업종에 적재된 분기가 없으면 `quarters`와 `dongs`가 빈 배열이다. [지표 정의와 개발 인계](../analysis/dong-industry-stats.md#개발-인계) · [API와 화면 대조](../implementation/2026-11-21-dong-industry-detail.md)
