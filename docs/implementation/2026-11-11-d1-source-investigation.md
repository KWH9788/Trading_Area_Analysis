# D1-1 원천 API 확인 기록 (진행 중)

## 목적과 적용 기준

TA-001~TA-003에 따라 분기 통계와 현재 인구의 원천 및 실제 샘플 응답을 확인한다. 이 기록은 수집 파이프라인이나 D1 완료를 의미하지 않는다.

## 확인 내용

- [추정매출](https://data.seoul.go.kr/dataList/OA-15572/S/1/datasetView.do): 상권·업종·분기별 추정치. 원천 안내의 금액 단위는 원이며 공공누리 1유형이다. `THSMON_SELNG_AMT`의 이름만으로 월 단위라고 해석하지 않는다. 원천 FAQ는 분기 매출이라 설명한다.
- [점포](https://data.seoul.go.kr/dataList/OA-15577/A/1/datasetView.do): 전체 점포 수는 일반점포 수와 프랜차이즈 점포 수의 합이라고 설명한다. 일반점포를 독립 개인가게로 단정하지 않는다. 데이터 정보의 갱신주기는 연간으로 표시되어 있어 실제 갱신 주기 확인이 필요하다.
- 두 통계는 기준 분기·상권·업종 코드가 응답에 있다. 2024년부터 공간 단위 변경이 있었다는 원천 안내가 있으므로 시점별 경계 및 코드 일치 여부는 추가 검증한다.
- [실시간 도시데이터](https://data.seoul.go.kr/dataList/OA-21285/A/1/datasetView.do): 한 번에 한 장소만 요청하며 샘플 키는 광화문·덕수궁에 제한된다. 관측값의 `PPLTN_TIME`, 인구 최소·최대와 수집 시각을 구분한다. 샘플 응답이므로 현재 운영 데이터라고 가정하지 않는다.
- `POI109`로 샘플 요청 시 응답에 `POI009`가 반환됐다. 아래 추가 실험에서 샘플 키가 요청한 장소를 검증하는 데 적합하지 않음을 확인했다.
- 실시간 데이터는 속보성이며 오류에 대한 과거 보정치를 제공하지 않는다는 [서울시 품질 오류 안내](https://data.seoul.go.kr/together/notice/datasetNoticeView.do?bbsCd=10008&ditcCd=&pageIndex=1&seq=80d6f0ee7267f416f3f199e85d4da68e)를 확인했다. 과거 분석에 활용할 때 품질 공지와 한계를 검토해야 한다.

## 실제 샘플 응답 확인

2026-11-11, Python 3.13.5, 샘플 키, HTTP 요청으로 아래 세 요청에서 JSON 정상 결과 `INFO-000`을 확인했다. 단순 조사이며 응답 원본을 저장하지 않았다. 공개 샘플 키는 발급받은 인증키의 호출 한도와 실제 대상 접근을 확인하지 못한다.

```text
http://openapi.seoul.go.kr:8088/sample/json/VwsmTrdarSelngQq/1/2/
http://openapi.seoul.go.kr:8088/sample/json/VwsmTrdarStorQq/1/2/
http://openapi.seoul.go.kr:8088/sample/json/citydata/1/5/POI109
```

매출 응답에서 상권·업종·분기와 매출 금액·건수를, 점포 응답에서 동일 코드와 일반·프랜차이즈 점포 수를, 인구 응답에서 장소·인구 범위·관측 시각을 확인했다. 샘플 행과 총 건수는 조회 시점에 따라 달라질 수 있다. 서로 다른 응답을 같은 상권으로 결합하지 않았다.

### 장소 코드 추가 확인 (2026-11-11)

공개 샘플 키로 `POI009`, `POI109`, `POI055`, `INVALID`를 각각 요청한 결과 모두 정상 코드 `INFO-000`과 `AREA_CD=POI009`, `AREA_NM=광화문·덕수궁`을 반환했다. 공식 안내도 샘플 키의 조회 장소를 광화문·덕수궁으로 제한한다. 따라서 앞선 불일치는 **샘플 키가 요청 코드를 그대로 검증하지 않는 동작으로 재현**되며, 유효하지 않은 코드에도 정상 응답이 나올 수 있다. 샘플 성공을 실제 인증키의 장소 코드 유효성 증거로 사용하지 않는다.

[2025년 공식 공지](https://data.seoul.go.kr/together/notice/datasetNoticeView.do?bbsCd=10008&seq=27399e1302ead42db866fa14824c4c56)는 `POI009`를 광화문·덕수궁, `POI109`를 잠실종합운동장으로 표기한다. 반면 [2026년 3월 공지](https://data.seoul.go.kr/together/notice/datasetNoticeView.do?bbsCd=10008&ditcCd=&pageIndex=1&seq=5b81e643725fe82dc5a8ecaca38a3c7c)는 `POI109`를 광화문·덕수궁으로 표기하여 자료 간 불일치가 있다. 공지의 오기나 실제 변경 여부는 확인되지 않았으며 최신 장소 목록과 발급받은 키의 응답을 대조해야 한다. 요청 코드와 응답 코드는 별도로 보존하고 불일치 시 적재를 보류한다.

### 페이지 경계와 이용 조건 추가 확인

2026-11-11 공개 샘플 키로 매출 `VwsmTrdarSelngQq`와 점포 `VwsmTrdarStorQq` 각각에 `1/5`, `1/6`, `2/2`를 요청했다. 두 서비스 모두 `1/5`는 `INFO-000`과 5행, `2/2`는 `INFO-000`과 1행, `1/6`은 최상위 `RESULT.CODE=ERROR-335`를 반환했다. 성공 응답의 서비스별 `RESULT.CODE`와 오류 응답의 최상위 `RESULT.CODE` 구조가 다르다. 이는 샘플 키에 대한 확인이며 실제 인증키의 최대 페이지 크기나 호출 예산은 확인하지 않았다. [공식 Open API 안내](https://data.seoul.go.kr/together/guide/useGuide.do) 역시 샘플 키의 조회 범위를 5행으로 안내한다.

[실시간 도시데이터 원천 설명](https://data.seoul.go.kr/dataList/OA-21285/A/1/datasetView.do)은 공공누리 1유형을 표시하고 단기체류 외국인(90일 이하)이 인구 추정에서 제외된다고 설명한다. [서비스 안내](https://data.seoul.go.kr/dataVisual/seoul/guide.do)는 실시간 인구를 5분 단위로 설명하며 다른 데이터 항목의 갱신 주기는 서로 다를 수 있다. 원천 갱신 주기와 우리 수집 주기는 별도로 정해야 한다.

샘플 요청은 서울시 문서에 기재된 HTTP 주소를 사용했다. 실제 인증키가 URL 경로에 들어가므로, 운영 수집 구현 전 암호화 전송 지원 여부를 확인하고 키 노출 위험을 검토해야 한다. 이를 확인하기 전 실제 키를 이 명령에 넣지 않는다.

### 공개 샘플 재현 명령과 전송 조사

- `python scripts/collect_public_samples.py`는 공개 샘플 키만 사용하며, 매출·점포·인구 JSON 및 실행 시각과 각 성공·실패를 `data/raw/seoul-public-samples/` 아래 별도 폴더에 저장한다. 운영 인증키나 사용자 지정 장소는 받지 않는다. 실행 방식은 [개발 환경](../operations/development.md)에 기록한다.
- 2026-11-11 실제 공개 API 호출 세 건 모두 성공해 실행 폴더 `20261111T135645Z-26dc6992`에 원본과 실행 기록을 저장했다. 이는 샘플 수집 성공이지 운영 인증키 수집·정제·DB 적재 완료가 아니다.
- `python -m unittest discover -s tests/integration -p test_public_samples.py -v` 종료 코드 0: 합성 응답으로 일부 실패 보존, 타임아웃, 장소 불일치 거부를 확인했다. 최초 샌드박스 실행은 임시 폴더 권한 거부로 실패했고 외부 실행으로 재검증했다.
- 공개 샘플에 HTTPS 포트 8088은 TLS 연결 실패, 기본 HTTPS 포트 443은 8초 제한에서 시간 초과였다. 이 환경에서 두 경로는 검증되지 않았으며 서울시가 다른 안전한 경로를 제공하지 않는다는 뜻은 아니다. 실제 인증키 테스트는 보류한다.
- 서울시의 [실시간 도시데이터 HTTPS 문의 답변](https://data.seoul.go.kr/together/notice/inquireView.do?bbsCd=10003&ditcCd=QNA01&seq=1d2186fcde0d53cbbb2814bec743624a)은 해당 서비스에서 HTTPS 제공이 불가하다고 안내한다. 다른 서비스 전체에 확대 적용하지 않는다. 키 전송을 시작하기 전에 노출 위험과 가능한 운영 방식을 결정해야 한다.
- 실제 보관한 공개 샘플을 다시 확인한 결과 매출 5행은 2022년 2분기, 점포 5행은 2026년 2분기다. 비교 가능한 실제 표본으로 간주하지 않는다. 확인한 핵심 필드·키 후보·미확인 조건은 [데이터 명세](../api/data-contract.md)에 기록했다.
- 실행 환경 점검에서 Python 3.13.5, Docker 클라이언트 29.4.3을 확인했다. Docker 엔진은 연결되지 않았고 DB 기동은 수행하지 않았다. 샌드박스에서 Java 버전 명령은 응답하지 않았으나 외부 환경에서 Java 23.0.2를 확인했다. Java·Spring 버전 선택이나 빌드 검증은 아직 하지 않았다.

## 미완료와 다음 행동

- D1-1 진행 중: 실제 인증키별 일일·분당 호출량, 페이징 경계·오류 응답과 안전한 전송 방식을 확인한다. 공개 샘플의 경계와 인구 갱신·이용 조건은 위에 기록했다.
- 대상 상권 2곳·업종·연속 분기와 장소를 선정하고, 실제 인증키로 재현 가능한 최소 수집 명령과 수집 기록을 구현한다. 비밀값과 원본을 Git에 넣지 않는다.
- 실제 인증키 수집·정제·DB 적재와 제품 전체 흐름 검증은 수행하지 않았다. GitHub CLI 로그인과 저장소 WRITE 권한을 확인했다.

## D1-2 백엔드·DB 초기 구성 (2026-11-11)

공식 Spring Initializr로 Java 대상 21, Spring Boot 4.0.9, Gradle Wrapper 9.8.2, JDBC·PostgreSQL 드라이버 기반의 최소 프로젝트를 만들었다. Docker Compose의 PostgreSQL 17과 `collection_run` 초기 스키마는 비밀값을 환경변수로 받는다. 데이터 원천 테이블과 배치 처리는 아직 없다. 재현 명령·환경변수·초기화 제약은 [개발 환경](../operations/development.md)을 따른다.

- Windows JDK 23.0.2에서 `backend/gradlew.bat test` 종료 코드 0: H2 연결과 `SELECT 1` 확인.
- Docker Desktop 29.4.3에서 별도 테스트 프로젝트로 PostgreSQL 17 기동과 healthy 상태 확인, `schema.sql` 재실행 후 합성 수집 이력 한 행의 트랜잭션 저장·조회·롤백 확인. 모두 종료 코드 0.
- 별도 프로세스에 테스트용 PostgreSQL 접속 환경변수를 설정한 `backend/gradlew.bat test --rerun-tasks` 종료 코드 0: Spring JDBC를 통해 PostgreSQL `SELECT 1` 확인.
- 위 검증은 초기 환경과 합성 데이터의 연결 검사다. 실제 원천 데이터 적재·중복 방지·마이그레이션·영속성 복구는 검증하지 않았다. JDK 21 자체와 다른 팀원 환경에서도 아직 실행하지 않았다.

## 수집 실행 이력 및 CI (2026-11-11)

`CollectionRuns`는 실행 ID·소스·시작 시각을 저장하고 실행 중인 건만 성공·부분 성공·실패로 종료한다. 없는 ID와 이미 끝난 실행의 재종료는 false로 반환하며, 잘못된 상태는 거부한다. 동일 ID 중복은 DB 제약으로 거부한다. 실제 수집기와 아직 연결되지 않았으며 호출량·읽기·적재·제외 건수는 아직 저장하지 않는다.

- `backend/gradlew.bat test --rerun-tasks`: H2와 별도 PostgreSQL 17 환경에서 각각 종료 코드 0. 시작·중복·종료·재종료·없는 ID·잘못된 상태를 합성 데이터로 확인했다. PostgreSQL에서는 중복 삽입 오류 후 트랜잭션이 중단되므로 해당 검사를 마지막에 두고 테스트를 롤백한다.
- PR 워크플로에 `product-tests`를 추가하고 기존 보호 필수 검사인 `required-checks`의 의존 조건에 넣었다. 서버 보호의 필수 검사 이름은 변경하지 않았다. CI 실행 결과는 PR에서 별도 확인한다. CI는 H2와 공개 샘플의 합성 실패 테스트이며 PostgreSQL 및 실제 API는 실행하지 않는다.
- 테스트 스키마는 H2와 PostgreSQL의 공통 범위로 별도 정의했으며 운영 스키마와의 차이·마이그레이션 자동화는 추후 점검한다.
