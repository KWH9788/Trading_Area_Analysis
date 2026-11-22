# 프로젝트 서버 운영

팀원은 Tailscale에서 지정 기기의 18090 포트로 대시보드에 접속한다. PostgreSQL 17은 프로젝트 전용 Docker 네트워크에서 동작한다. 이전 독립 DB 컨테이너와 접속 터널은 철회했고 기존 볼륨과 초기 백업은 보관했다.

## 팀 서버 DB 조회

Tailscale SSH 접근 권한이 있는 기기에서 팀 서버에 로그인한다.

```sh
ssh data@100.120.80.79
```

서버에 로그인한 뒤 배포 디렉터리에서 DB 컨테이너의 `psql`을 연다. 조회 계정은 `dashboard`이고 데이터베이스는 `trading`이다. 비밀번호는 컨테이너 환경 변수에서 전달한다.

```sh
cd ~/.local/share/trading-area-project/infra/server
docker compose exec db sh -c 'PGPASSWORD="$READER_PASSWORD" psql -h 127.0.0.1 -U dashboard -d trading'
```

`trading=>` 프롬프트에서 `SELECT * FROM seoul_2025.sales LIMIT 10;`으로 조회하고 `\q`로 종료한다. 생활인구 조회 뷰·원본 열·파일 위치는 [2025년 분석 자료](../analysis/2025-server-inputs.md)에서 확인한다.

## 행정동 경계 적재와 공통 자료 조회

`dong_raw.dong_boundaries`는 서울시 행정동 영역 ZIP의 코드별 경계다. `dong_code`가 기본키이며 `geometry_wkb`는 원본 좌표계 EPSG:5181의 WKB(도형 바이너리)다. 원천 속성, 서울시 목록 갱신일, ZIP SHA-256을 함께 보관한다. ZIP 위치와 통계 조회 테이블은 [공통 RAW](../planning/roadmap.md#분석시스템-공통-raw-선정)에 있다.

[팀 서버 DB 조회](#팀-서버-db-조회)의 읽기 계정에서 아래처럼 조회한다. 매출·점포를 서로 결합할 때는 행정동 코드, 분기, 서비스 업종 코드가 모두 같아야 한다. 생활인구는 관측일과 시간으로 필터링한 뒤 행정동 코드로 경계를 조회한다.

```sql
SELECT d.dong_name, s."당월_매출_금액", t."전체_점포_수"
FROM dong_raw.dong_boundaries d
JOIN dong_raw.sales_2026 s ON s."행정동_코드" = d.dong_code
JOIN dong_raw.stores_2026 t USING ("행정동_코드", "기준_년분기_코드", "서비스_업종_코드")
WHERE d.dong_code = '11110515'
  AND s."기준_년분기_코드" = '20262' AND s."서비스_업종_코드" = 'CS100010';

SELECT p."일자", p."시간", d.dong_name, p."생활인구합계"
FROM dong_raw.population_250m p
LEFT JOIN dong_raw.dong_boundaries d ON d.dong_code = btrim(p."행정동코드")
WHERE btrim(p."행정동코드") = '11110515'
  AND p."일자" = '20261031' AND p."시간" = '14';
```

경계를 다시 적재하려면 SHP를 읽을 수 있는 Python 환경(`pyshp`, `pyproj`, `shapely`)에서 저장소 루트의 원본 ZIP을 사용한다. SQL은 원본 도형을 담으므로 임시 파일로 둔다. 팀 서버의 `trading` DB에 관리자 권한으로 실행한다. 같은 원본을 다시 실행하면 추가 행이 0개다.

```sh
load_sql=$(mktemp)
.venv/bin/python scripts/load_dong_boundaries.py > "$load_sql" &&
  ssh -o BatchMode=yes data@100.120.80.79 \
    'cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U postgres -d trading -f -' < "$load_sql"
```

코드 대조 범위와 미일치 목록은 [경계 적재 검증 기록](../implementation/2026-11-21-dong-boundaries.md)에 있다.

## 월별 행정동 코드 조회와 적재

`dong_raw.dong_codes`에는 서울시 생활인구 안내 페이지의 ‘전국 행정동 코드정보’ ZIP에서 서울 행만 적재한다. `base_month`와 `dong_code`가 기본키다. 250m 기반 행정동 생활인구의 관측월과 코드를 사용해 당시 자치구·행정동 이름을 조회한다.

```sql
SELECT c.district_name, c.dong_name, p."생활인구합계"
FROM dong_raw.population_250m p
JOIN dong_raw.dong_codes c
  ON c.base_month = left(p."일자", 6) AND c.dong_code = btrim(p."행정동코드")
WHERE p."일자" = '20261031' AND p."시간" = '14' AND c.dong_code = '11230515';
```

재적재할 때는 [서울시 생활인구 안내](https://data.seoul.go.kr/dataVisual/seoul/seoulLivingPopulation.do)에서 내려받아 해시를 고정한 ZIP을 `data/raw/dong-code-reference/SEOUL_ADMI_202301_202610.zip`에 둔다. 저장소 루트에서 `python3 scripts/load_dong_codes.py`로 트랜잭션을 생성한 뒤 위 경계 적재와 같은 관리자 `psql` 절차로 적용한다. 지원하는 관측월과 도형 확인 상태는 [코드표 검증 기록](../implementation/2026-11-21-dong-codes.md)에 있다.

## 행정동 생활인구 일별 갱신

지도용 250m 생활인구 과거 파일을 적재한 DB에서 시작한다. 일별 서비스는 시작 시 한 번, 이후 한국 시간 매일 오전 9시에 실행한다. 마지막으로 적재된 관측일 다음 날부터 날짜별로 조회하고, 한 실행에서 최대 31일을 처리한다. 소스가 아직 해당 날짜를 제공하지 않으면 다음 실행에서 같은 날부터 확인한다. 서울시 공개 목록은 Open API의 최근 2개월 제공을 안내하므로, 그 범위를 넘긴 공백은 같은 250m 월별 파일로 먼저 채운다. [서울시 원천과 이용 조건](https://data.seoul.go.kr/dataList/OA-23016/S/1/datasetView.do)

하루의 모든 페이지에서 관측일·건수·동별 24개 시간과 중복 여부를 대조한다. 검사를 마친 날을 기존 `dong_raw.population_250m`에 추가하고 `dong_raw.population_250m_refresh`에 관측일·수집 시각·적재 시각·행 수를 같은 트랜잭션으로 남긴다. 누락·충돌·호출 오류가 있는 날은 중단하고 이후 날짜를 건너뛰어 적재하지 않는다. 역사 자료의 `*`와 같은 값은 결측으로 유지한다. 최신 관측월 코드표의 적재가 늦으면 조회 API는 이전 등록 코드표를 사용한다.

팀 운영에서 먼저 조회 JAR에 최신 관측월 코드표 처리 변경을 배포한다. 서버의 `infra/server`에서 관리 계정으로 마이그레이션을 한 트랜잭션으로 적용한다. 이 과정은 정규화한 날짜·시간·행정동 키에 유일 인덱스를 만들고 기존 수집 계정에 대상 테이블 읽기·삽입 권한을 준다.

```sh
docker compose exec -T db psql -U postgres -d trading -1 -v ON_ERROR_STOP=1 < dong_population_refresh.sql
```

서울시 명세의 요청 주소는 HTTP이며 키는 URL 경로에 포함된다. 서버의 기존 서울시 키 파일 `.env.seoul-population-key`는 읽기 전용으로 마운트한다. 전송 조건과 인증키 호출 한도를 확인한 환경에서 갱신 서비스를 시작한다. 한 페이지는 최대 1,000행이며 공개 표본의 10,248행을 기준으로 하루치 조회에 11회가 필요하다. 실행·오류 로그에는 키와 URL을 기록하지 않는다.

```sh
docker compose -f compose.yaml -f compose.dong-population.yaml up -d --build --no-deps dong-population-daily
docker compose -f compose.yaml -f compose.dong-population.yaml logs --tail 30 dong-population-daily
docker compose exec -T db psql -U postgres -d trading -c \
  'SELECT observed_on, row_count, collected_at, loaded_at FROM dong_raw.population_250m_refresh ORDER BY observed_on DESC LIMIT 7;'
```

첫 실행 뒤 이력의 최신 관측일과 `/api/dongs/population` 응답의 `periodEnd`가 일치하는지 대조한다. 반복 실행에서 이미 적재된 날의 행 수와 증거 기록이 유지되는지 확인한다. 일시 중지에는 같은 Compose 파일 조합으로 `stop dong-population-daily`를 사용한다. [구현 및 검증 범위](../implementation/2026-11-22-dong-population-refresh.md)

2026-11-22에 시연 JAR와 일별 서비스를 적용했다. 첫 실행은 11월 1~18일 184,464행을 추가했고 지도 API의 최신 관측일이 11월 18일로 바뀌었다. [운영 확인 기록](../implementation/2026-11-22-daily-dong-refresh-operations.md)

## 행정동 분기 업종 통계 적재

Tailscale SSH 접근과 관리자 실행이 가능한 기기에서 저장소 루트의 Git Bash 또는 POSIX 셸을 사용한다. 실행 명령은 초기 적재와 재적재에 공통이다. `psql -1`이 전체 실행을 한 트랜잭션에 담고 `ON_ERROR_STOP`으로 SQL 오류 시 롤백한다. 원천을 읽어 두 결과 테이블을 갱신하고 `dashboard`에 읽기 권한을 준다. 같은 원천의 재실행에서는 두 INSERT의 적용 행과 DELETE가 모두 0이며 기존 적재 시각과 표시 설정이 유지된다.

```sh
ssh -o BatchMode=yes -o ConnectTimeout=7 -o StrictHostKeyChecking=yes data@100.120.80.79 \
  'cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db psql -X -1 -v ON_ERROR_STOP=1 -U postgres -d trading -f -' \
  < infra/server/dong_industry_stats.sql
```

저장소 루트에서 분석 Python으로 읽기 계정 대조를 실행한다. 전 업종의 동 코드·키 중복·원천 관측 및 결측 수와 커피·음료의 값·전년 동기 대비·백분위를 확인한다. 출력에 현재 표시 설정과 개발 인계 사례가 포함된다.

```powershell
.venv/Scripts/python.exe -m analysis.src.verify_dong_industry_stats
```

팀 서버 PostgreSQL에서 합성 적재 SQL을 검사할 때는 아래처럼 실행한다. 합성 원천은 임시 테이블을 사용하고 격리된 결과 스키마는 롤백한다. 독립 PostgreSQL에서는 `DONG_STATS_TEST_DSN`으로 합성 검사 연결을 지정할 수 있다. [지표 정의와 개발 인계](../analysis/dong-industry-stats.md)

```powershell
$env:DONG_STATS_TEST_SSH = '1'
.venv/Scripts/python.exe -m pytest -q analysis/tests/test_dong_industry_stats.py analysis/tests/test_dong_flow.py
```

### 업종 표시 프리셋 전환

팀 DB의 관리자 `psql`에서 `preset`을 A, B, C 중 적용할 값으로 설정하고 아래 문장을 실행한다. UPDATE는 표시 여부를 바꾸며, 뒤의 SELECT에서 지표별 적용 결과를 확인한다. A/B/C 이외의 값은 설정을 갱신하지 않는다.

```sql
\set ON_ERROR_STOP on
\set preset A

BEGIN;
UPDATE dong_stats.industry_display_items
SET visible = (:'preset' = ANY(presets))
WHERE :'preset' IN ('A', 'B', 'C')
  AND visible IS DISTINCT FROM (:'preset' = ANY(presets));

SELECT metric_key, display_name, visible
FROM dong_stats.industry_display_items
ORDER BY display_order;
COMMIT;
```

## 행정동 분기 업종 통계 자동 갱신

기존 분기 자료와 가공 지표가 있는 팀 DB에서 시작한다. 서비스는 시작 시 한 번, 이후 한국 시간 매일 오전 9시 15분에 현재 DB의 다음 완료 분기를 확인한다. 서울시 매출·점포 API에 같은 분기를 요청한다. 둘 중 하나라도 공개 전이면 기존 분기가 계속 조회된다. 기존 분기의 공식 정정은 수동 확인 대상으로 둔다. [매출 원천](https://data.seoul.go.kr/dataList/OA-22175/S/1/datasetView.do) · [점포 원천](https://data.seoul.go.kr/dataList/OA-22172/S/1/datasetView.do)

두 원천의 페이지별 건수·분기·키를 검증한 뒤 원천과 가공 지표를 같은 트랜잭션에 추가한다. 기존 지표 산식과 표시 설정을 재사용한다. 원천이나 지표 검증에 실패하면 두 원천과 지표의 추가를 모두 롤백한다. 성공한 분기만 `dong_stats.industry_quarter_refresh`에 원천별 행 수, 지표 행 수, 수집 시각과 적재 시각을 남긴다.

서버 `infra/server`에 새 Compose와 마이그레이션, 갱신된 `dong_industry_stats.sql`을 둔다. `scripts/`에는 업종 갱신기와 같은 버전의 생활인구 갱신기를 둔다. 서울시 키와 HTTP 전송 조건은 [생활인구 운영 절차](#행정동-생활인구-일별-갱신)를 따른다. API는 요청당 최대 1,000행을 사용한다. 2026년 2분기와 같은 크기라면 공개 확인 2회와 전체 매출 17회·점포 36회가 필요하다.

```sh
docker compose exec -T db psql -X -1 -v ON_ERROR_STOP=1 -U postgres -d trading < dong_industry_refresh.sql
docker compose -f compose.yaml -f compose.dong-industry.yaml up -d --build --no-deps dong-industry-daily
docker compose -f compose.yaml -f compose.dong-industry.yaml logs --tail 30 dong-industry-daily
docker compose exec -T db psql -U postgres -d trading -c \
  'SELECT * FROM dong_stats.industry_quarter_refresh ORDER BY quarter DESC LIMIT 4;'
```

새 분기가 공개된 뒤에는 적재 이력과 `/api/dongs/catalog` 기준 분기, `/api/dongs/industry-detail`의 최신 분기를 대조한다. 공개 대기 중에는 로그가 `waiting for both releases`를 표시하고 기존 분기가 조회된다. 일시 중지는 같은 Compose 조합으로 `stop dong-industry-daily`를 실행한다. 매출·점포 원천과 가공 지표를 수동으로 갱신할 때는 위 자동 서비스를 잠시 중지하고 [수동 적재 절차](#행정동-분기-업종-통계-적재)를 따른다.

## 조기 폐업 분석 자료 조회

[팀 서버 DB 조회](#팀-서버-db-조회)와 같은 Tailscale SSH 경로에서 `dashboard` 읽기 계정으로 `trading`의 `early_closure_v1`을 사용한다. 아래 문장으로 원본 파일 8개의 출처·버전·적재 행 수를 확인한다.

```sql
SELECT filename, catalog_url, catalog_modified, sha256, loaded_rows
FROM early_closure_v1.source_file
ORDER BY filename;
```

| 테이블 | 단위와 범위 | 주요 열 |
| --- | --- | --- |
| `source_file` | 분석에 사용한 원본 1개 | 파일명·출처 URL·수정일·한국 시각 기준 다운로드 날짜·SHA-256·적재 행 수. 인허가는 가정한 관측 종료일과 원본·중복 진단 추가 |
| `permit` | 2023~2025년 휴게음식점 커피숍의 정리한 인허가 1건 | `source_year`, `record_no`, `opened`, `closed`, `district_id`, `district`, `dong`, `stable_location`, `status` |
| `sales` | 2022~2023년 행정동·분기·커피·음료(`CS100010)) | `quarter`, `area`, `industry`, `sales_name`, 거래 건수 `transactions`, 추정매출액(원) `sales_won` |
| `stores` | 2022~2023년 행정동·분기·커피·음료(`CS100010)) | `quarter`, `area`, `industry`, `store_name`, 전체 점포 `stores`, 개업 `openings`, 폐업 `closures` 및 공표율(%) `opening_pct`, `closure_pct` |
| `district` | 참고 경계의 자치구 1곳 | `district_code`, `district` |

각 분석 테이블의 `source_file`은 `source_file.filename`에 대응한다. 인허가 번호·업소명·상세 주소는 DB 공유 자료에서 제외했다. `record_no`는 해당 버전과 연도 안에서만 쓰는 행 번호다. 날짜·수치 결측은 SQL `NULL`로 조회된다. 폐업 분모를 계산할 때는 `eligible` 상태, 파일의 관측 종료일과 6개월·12개월의 관찰기간을 함께 적용한다. [분석 방법과 해석 범위](../analysis/coffee-early-closure.md)

조기 폐업 노트북은 기본 실행에서 이 스키마를 읽기 전용 트랜잭션으로 조회한다. [노트북 실행](development.md#서울-커피숍-조기-폐업-분석)

예를 들어 다음 쿼리로 2023년·2024년의 12개월 결과를 대조한다. 예상값은 각각 199/1,516건과 128/1,225건이다.

```sql
SELECT p.source_year,
       count(*) FILTER (WHERE p.closed <= p.opened + interval '12 months') AS early_closed,
       count(*) AS observed
FROM early_closure_v1.permit AS p
JOIN early_closure_v1.source_file AS f ON f.filename = p.source_file
WHERE p.source_year IN (2023, 2024) AND p.status = 'eligible'
  AND p.opened + interval '12 months' <= f.observation_cutoff
  AND (p.closed IS NULL OR p.closed <= f.observation_cutoff)
GROUP BY p.source_year
ORDER BY p.source_year;
```

## 조기 폐업 분석 자료 초기 적재

새 DB에 고정 버전 `early_closure_v1`을 초기 적재할 때 사용한다. [로컬 원본과 분석용 환경](development.md#로컬-원본으로-재현)을 준비하고 저장소 루트에서 실행한다. 지정 서버의 DB 컨테이너를 운영할 권한이 필요하다.

```sh
(
  set -e
  load_sql=$(mktemp)
  trap 'rm -f "$load_sql"' EXIT
  python -m scripts.load_early_closure > "$load_sql"
  ssh -o BatchMode=yes -o ConnectTimeout=7 -o StrictHostKeyChecking=yes data@100.120.80.79 \
    'cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U postgres -d trading -f -' < "$load_sql"
)
```

적재기는 원본 해시를 확인하고 기존 분석 로더로 자료를 정리한다. 파일별 적재 행 수가 일치하면 같은 트랜잭션에서 읽기 권한을 부여하고 커밋한다. 이미 스키마가 있거나 검증에 실패하면 기존 DB 상태를 보존한다. 적재 후 [읽기 계정으로 원본 목록과 분석 집계](#조기-폐업-분석-자료-조회)를 대조한다.

## 2025년 통계분석 재현

Tailscale SSH 접근 권한과 서버 호스트 키가 등록된 기기에서 저장소 루트의 다음 명령을 실행한다. 팀 서버의 `dashboard` 계정으로 집계하며, 한 읽기 전용 스냅샷 안에서 실행한다.

```sh
mkdir -p workspace/seoul-2025
ssh -o BatchMode=yes -o ConnectTimeout=7 -o StrictHostKeyChecking=yes data@100.120.80.79 'cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db sh -c '\''PGPASSWORD="$READER_PASSWORD" psql -X -h 127.0.0.1 -U dashboard -d trading -v ON_ERROR_STOP=1 -f -'\''' < analysis/src/seoul_2025.sql > workspace/seoul-2025/summary.txt
```

종료 코드 0과 마지막 `COMMIT`을 확인한다. 결과에는 입력 식별자, 원천별 분기 키 대조, 커피·음료 골목상권의 지표별 사분위수와 후보 값, 생활인구 유형별 관측 범위와 24시간 평일·주말 비교가 포함된다. 재현 시 조회 시각을 제외한 집계값과 입력 식별자를 대조한다. [분석 결과와 표시 기준](../analysis/2025-server-results.md)

## 2025년 커피·음료 매출 요인 탐색

[팀 서버 DB 조회](#팀-서버-db-조회)와 같은 접근 권한을 사용한다. 저장소 루트에서 두 명령을 실행한다. 각각 읽기 전용 트랜잭션에서 같은 원천을 읽는다.

```sh
mkdir -p workspace/coffee-sales-factors
ssh -o BatchMode=yes -o ConnectTimeout=7 -o StrictHostKeyChecking=yes data@100.120.80.79 'cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db sh -c '\''PGPASSWORD="$READER_PASSWORD" psql -X -q --csv -h 127.0.0.1 -U dashboard -d trading -v ON_ERROR_STOP=1 "$@" -f -'\'' sh' < analysis/src/coffee_sales_factors.sql > workspace/coffee-sales-factors/panel.csv
ssh -o BatchMode=yes -o ConnectTimeout=7 -o StrictHostKeyChecking=yes data@100.120.80.79 'cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db sh -c '\''PGPASSWORD="$READER_PASSWORD" psql -X -q --csv -h 127.0.0.1 -U dashboard -d trading -v ON_ERROR_STOP=1 "$@" -f -'\'' sh -v summary=1' < analysis/src/coffee_sales_factors.sql > workspace/coffee-sales-factors/summary.csv
```

각 명령의 종료 코드 0을 확인한다. 고정된 2025년 자료에서 첫 CSV는 상권·분기별 4,120행, 두 번째 CSV는 결과 분기·지표·매출 집단별 12행이다. 첫 CSV에서 빈 값은 해당 원천 또는 변화량을 계산할 이력이 없거나 제외 조건에 해당함을 뜻한다. `prior_store_change`와 `prior_franchise_share_change_pp`는 결과 분기에 앞선 두 분기 간 차이다. [분모·제외 기준과 탐색 결과](../analysis/2025-coffee-sales-factors.md)

### 후보 탐색용 행정동 생활인구 집계

같은 팀 서버 조회 권한으로 저장소 루트에서 실행한다. 팀 서버 읽기 전용 계정으로 2025년 내국인 생활인구를 집계한다.

```sh
mkdir -p workspace/coffee-indicator-screening
ssh -o BatchMode=yes -o ConnectTimeout=7 -o StrictHostKeyChecking=yes data@100.120.80.79 'cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db sh -c '\''PGPASSWORD="$READER_PASSWORD" psql -X -q --csv -h 127.0.0.1 -U dashboard -d trading -v ON_ERROR_STOP=1 -f -'\''' < analysis/src/coffee_indicator_population.sql > workspace/coffee-indicator-screening/population.csv
```

종료 코드 0을 확인한다. 2025년 고정 자료에서 네 분기·두 시간대·424개 행정동별 3,392행과 CSV 헤더가 출력된다. 원본 목록 식별자, 달력 일수와 유효 일수가 각 행에 있다. 집계 결과는 [커피·음료 지표 탐색 노트북](development.md#커피음료-매출-지표-후보-탐색)에서 읽는다. [정의와 결과](../analysis/coffee-indicator-screening.md#행정동-내국인-생활인구-분포)

## 2025년 생활인구 원본 적재

서버의 `seoul_2025.living_file` 목록과 월별 ZIP 36개가 준비된 상태에서 초기 적재할 때 사용한다. 서버에는 Python 3.11 이상과 DB 컨테이너를 실행할 권한이 필요하다. 로컬 저장소 루트에서 실행한다.

```sh
ssh data@100.120.80.79 'cd ~/.local/share/trading-area-project && python3 -' < scripts/load_living_population_2025.py
ssh data@100.120.80.79 'cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db psql -X -1 -v ON_ERROR_STOP=1 -U postgres -d trading -f -' < infra/server/living_population_view.sql
```

첫 명령은 ZIP 해시와 유형별 헤더를 확인하고 두 테이블에 CSV를 적재한다. 파일별 행 수와 기본키를 검증한 뒤 한 트랜잭션으로 커밋한다. 대상 테이블이 이미 있거나 적재가 실패하면 기존 DB 상태를 보존한다. 두 번째 명령은 공통 조회 뷰를 만들고 조회 계정에 권한을 준다. 뷰가 이미 있으면 오류를 반환한다.

## 시작과 확인

서버의 배포 경로는 `~/.local/share/trading-area-project`다. 아래는 기존 구성의 시작 명령이다. 시연 대시보드를 다시 띄울 때는 [졸업작품 시연 배포](#졸업작품-시연-배포)의 Compose 명령을 사용한다.

```sh
docker compose up -d --wait db dashboard
docker compose ps
docker compose logs --tail 50 dashboard
docker compose run --rm --no-deps analysis
```

대시보드와 DB는 재시작 정책이 적용된다. 분석은 실행할 때마다 보관한 원본에서 표와 차트를 만든다. 운영 중인 인구 수집기는 [D13 정각 인구 수집](#d13-정각-인구-수집)을 따른다. 15분 반복 수집의 수동 실행은 [개발 환경](development.md#d3-현재-인구-표본-수집적재)을 참고한다. 운영 수집기와 수동 수집기를 동시에 실행하면 먼저 DB 잠금을 얻은 쪽만 수집한다.

## D13 정각 인구 수집

서버의 프로젝트 경로에 `scripts/run_population_loop.py`와 `infra/server/compose.hourly.yaml`을 배포한다. 키는 [서울 열린데이터광장 일반 인증키](https://data.seoul.go.kr/together/guide/useGuide.do)다. 기존에 키가 저장되어 있으면 다시 입력할 필요가 없다. 최초 설정이나 키 교체 시 서버의 배포 디렉터리에서 Bash로 숨김 입력해 저장한다. 호출은 원천의 HTTP 주소를 사용한다.

```sh
cd ~/.local/share/trading-area-project/infra/server
umask 077
read -rs -p '서울시 일반 인증키: ' seoul_key && test -n "$seoul_key" && printf '%s' "$seoul_key" > .env.seoul-population-key
unset seoul_key
chmod 600 .env.seoul-population-key
docker compose -f compose.yaml -f compose.hourly.yaml up -d --no-deps --build --force-recreate population-hourly
```

키 파일은 컨테이너에 읽기 전용으로 마운트한다. 수집기는 광화문·덕수궁(`POI009`)에 대해 한국 시간 정각부터 첫 60초 사이에 한 번만 예약한다. 한 번의 예약에는 기존 수집기의 제한된 HTTP 재시도가 적용된다. 정각을 지나 복구되면 이전 시간대를 다시 호출하지 않으며, 이미 저장된 미적재 응답은 원본 재호출 없이 적재를 다시 시도한다.

정각 이후 서버에서 다음 명령을 실행해 `scheduled`·`raw_run`·`status`·`calls`를 확인한다.

```sh
docker compose -f compose.yaml -f compose.hourly.yaml ps population-hourly
docker compose -f compose.yaml -f compose.hourly.yaml logs --tail 30 population-hourly
docker compose exec -T db psql -X -U postgres -d trading -c "SELECT started_at AT TIME ZONE 'Asia/Seoul' AS started_kst, status, failure_reason FROM collection_run WHERE source='population_hourly:POI009' ORDER BY started_at DESC LIMIT 5;"
docker compose exec -T db psql -X -U postgres -d trading -c "SELECT source_run, observed_at AT TIME ZONE 'Asia/Seoul' AS observed_kst, collected_at AT TIME ZONE 'Asia/Seoul' AS collected_kst, outcome FROM population_import_run WHERE area_code='POI009' ORDER BY collected_at DESC LIMIT 5;"
```

로그의 `raw_run`과 DB의 `source_run`을 대조한다. [대시보드 인구 현황](http://100.120.80.79:18090/#population)에서 **다시 조회**를 눌러 원본 관측 시각과 마지막 적재 응답의 수집 시각도 대조한다. 원천 관측 시각은 수집 예약 시각보다 앞설 수 있다.

관리자가 팀과 조율해 호스트 전체를 재부팅한 뒤에는 `/proc/sys/kernel/random/boot_id`가 바뀌었는지 확인한다. `docker compose -f compose.yaml -f compose.hourly.yaml ps`로 DB·대시보드·수집기가 복구됐는지, 화면이 열리는지, 다음 정각에 새 예약과 적재 기록이 남는지 확인한다.

## D12 가게 목록 배포 준비

기존 서버 볼륨에는 초기화 SQL이 다시 실행되지 않는다. D12 버전 배포 전 배포 디렉터리에서 아래 마이그레이션을 실행한다. 배포된 읽기 계정과 수집 계정의 기존 기본 권한은 [계정 SQL](../../infra/server/accounts.sql)에서 관리한다.

```sh
cd ~/.local/share/trading-area-project/infra/server
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U postgres -d trading -f - < ../store_schema.sql
docker compose build collector
```

D12가 포함된 JAR를 배포한 뒤 [대시보드 시작 절차](#시작과-확인)를 따른다. 경계 파일을 준비한 서버에서 아래와 같이 한 상권씩 수집한다. 마지막 인자를 `3110003`으로 바꿔 두 번째 상권을 수집할 수 있다. 서울시 인구 수집은 [D13 운영 절차](#d13-정각-인구-수집)를 따른다.

```sh
docker compose run --rm collector sh -c '
  export D12_STORE_DSN="host=db dbname=trading"
  export PGUSER="$SPRING_DATASOURCE_USERNAME" PGPASSWORD="$SPRING_DATASOURCE_PASSWORD"
  exec python -m scripts.collect_store_list --area "$1"
' sh 3110002
```

입력·출력 대조는 [D12 결과 확인](development.md#d12-가게-목록-수집과-조회)을 따른다.

## 설치와 복구

새 설치 시 저장소 구조를 유지하고 Java 21로 backend에서 `sh gradlew bootJar`를 실행하거나 같은 버전의 빌드 결과를 복사한다. 원본은 data/raw, 준비한 경계는 data/processed에 둔다. infra/server/.env에 DB_ADMIN_PASSWORD, READER_PASSWORD, COLLECTOR_PASSWORD를 서로 다른 임의 값으로 지정하고 DASHBOARD_BIND_IP에 팀 네트워크 주소를 넣는다. .env는 소유자만 읽도록 한다. 초기화 SQL은 컨테이너의 postgres 사용자가 읽을 수 있어야 한다. `docker compose build collector analysis`로 작업 이미지를 준비한다.

서버 배포 경로에서 backups 디렉터리를 준비한 뒤 infra/server에서 아래와 같이 백업한다. 복원 시험은 빈 별도 DB를 만들어 진행한다. pg_dump는 DB 자료를 보관하므로 원본 파일과 서버 접속 설정은 별도로 보관한다.

```sh
umask 077
docker compose exec -T db pg_dump -Fc -U postgres trading > "../../backups/trading-$(date -u +%Y%m%dT%H%M%SZ).dump"
```

## 보고서용 그림 생성

위의 커피·음료 탐색에서 생성한 분석표와 집계 CSV를 같은 실행 버전으로 준비한다. 저장소 루트에서 프로젝트 분석용 Python과 한글 글꼴(AppleGothic, Malgun Gothic, Noto Sans CJK KR 또는 NanumGothic)을 사용한다.

```sh
python analysis/src/coffee_report_figures.py
```

`workspace/coffee-sales-factors/`에 보고서용 200 dpi PNG 두 장을 저장한다. `coverage.png`는 분석표의 분기별 매출 관측·누락 수, `correlations.png`는 집계의 두 결과 분기·두 요인·세 집단에 해당하는 12개 상관계수를 표시한다. 원본과 생성물은 로컬에 보관한다. [그림 해설](../analysis/2025-coffee-sales-factors.md#보고서용-분석-과정과-그림-해설)

### 실습 노트북 실행

두 CSV를 준비하고 분석용 가상환경을 활성화한 뒤 저장소 루트에서 실행한다.

```sh
python -m jupyterlab analysis/notebooks/coffee_sales_factors.ipynb
```

[실습 노트북](../../analysis/notebooks/coffee_sales_factors.ipynb)의 모든 셀을 위에서부터 실행한다. 후보 상권·결과 분기·요인·매출 집단을 바꿔 계산표와 산점도를 확인할 수 있다. 마지막 검산 셀은 서버 집계 12행과 결과를 대조한다.

## 행정동 비교 검증 환경

운영 대시보드의 기존 서비스와 별개로 검증용 JAR를 팀 DB에 연결한다. `dashboard` 읽기 계정이 `dong_raw.population_250m`, `dong_raw.dong_codes`, `dong_raw.stores_2026`, `dong_raw.sales_2026`, `dong_stats.industry_quarter`, `dong_stats.industry_display_items`를 조회할 수 있어야 한다. 250m 이전 인구 테이블과 정각 수집 인구는 행정동 집계의 입력에서 제외한다.

참고 경계 생성, 검증 페이지 주소와 확인 조건은 [개발 환경](development.md#행정동-비교-검증-화면)을 따른다. 공식 경계 적재 및 기간 대응, 사용자 과제는 [시스템 구현 로드맵](../planning/system-roadmap.md#현재-구현-상태)에서 관리한다.

## 졸업작품 시연 배포

팀 Tailscale에 연결한 PC에서 [상권콕 시연 화면](http://100.120.80.79:18090/dongs.html)을 연다. 공통 8주 인구와 분기 업종 지표를 제공한다. 시연 기준은 2023년 참고 경계로 연결된 지도 422개 동과 목록 427개 동이다.

`compose.demo.yaml`은 대시보드의 JAR와 GeoJSON을 서버 배포 폴더의 `releases/dong-demo/current/`에서 읽기 전용으로 마운트한다. `current`는 배포한 소스 커밋 이름의 디렉터리를 가리킨다. 정각 수집기는 기존 경로의 JAR를 사용한다. 대시보드는 기존 팀 주소와 18090 포트를 사용한다. [실제 시연 검증 기록](../implementation/2026-11-21-dong-demo-deployment.md)

갱신하려면 [개발 환경](development.md#행정동-비교-검증-화면)에서 JAR와 GeoJSON을 생성한다. 배포 폴더의 `releases/dong-demo/<커밋 SHA>/`에 `service.jar`, `dong-boundaries.geojson`과 해시 목록을 전송해 대조한다. 해당 커밋의 `infra/server/compose.demo.yaml`도 같은 서버 경로에 둔다. 아래 명령은 서버 배포 폴더의 `infra/server`에서 실행한다. `release_id`에는 전송과 해시 확인을 마친 커밋 SHA를 사용한다.

```sh
release_dir=../../releases/dong-demo
test -f "$release_dir/$release_id/service.jar" && test -f "$release_dir/$release_id/dong-boundaries.geojson" &&
  ln -s "$release_id" "$release_dir/.next" &&
  mv -Tf "$release_dir/.next" "$release_dir/current" &&
  docker compose -f compose.yaml -f compose.hourly.yaml -f compose.demo.yaml \
    up -d --no-deps --force-recreate --wait --wait-timeout 30 dashboard
```

시연 주소에서 필터 변경, 지도 확대, 커서 옆 미리보기와 상세 패널의 동시 표시, 기준 분기 지표와 추세선을 확인한다. 경계가 없는 동은 목록에서 조회한다. API가 응답하지 않으면 위 Compose 파일 조합으로 `logs --tail 50 dashboard`를 실행한다. 직전 시연 버전으로 돌아가려면 `release_id`를 직전 버전으로 지정하고 다시 적용한다. 시연 전 대시보드를 복구할 때는 기존 JAR로 다음을 실행한다.

```sh
docker compose -f compose.yaml -f compose.hourly.yaml \
  up -d --no-deps --force-recreate --wait --wait-timeout 30 dashboard
```

### 외부 시연 링크

졸업작품 외부 시연 링크는 2026년 11월 26일 한국 시간 기준 하루가 끝날 때까지 누구나 사용할 수 있다. `compose.public-demo.yaml`에 설정한 `2026-11-27T00:00:00+09:00`에 연결이 종료된다. 연결이 종료되기 직전에도 마감 시간에 도달한 신규 조회는 `410`을 반환한다. 만료 후 실행하면 터널을 만들지 않고 종료한다.

공개 범위는 `/dongs.html`, 화면을 구성하는 정적 파일과 행정동 목록·경계·공통 8주 인구·분기 업종 상세의 `GET`·`HEAD` 조회다. 허용 경로는 `public-demo/proxy.py`에 정의한다. 기존 상권 비교 화면은 팀 Tailscale 주소에서 계속 이용할 수 있다. 터널은 대시보드와 같은 웹 네트워크에만 연결하고 호스트에 새 포트를 개방하지 않는다. 공개 응답에는 `Cache-Control: no-store`를 적용한다.

서버의 `infra/server`에서 `compose.public-demo.yaml`과 `public-demo/`를 함께 사용한다. 로그에 출력된 공개 HTTPS 주소 끝에 `/dongs.html`을 붙여 공유한다. Quick Tunnel은 재실행 시 주소가 바뀌며 가동 시간을 보장하지 않는다. 만료 전에 닫을 때는 마지막 명령을 실행한다. [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) · [실제 공개 검증 기록](../implementation/2026-11-21-public-demo-access.md)

```sh
docker compose -f compose.public-demo.yaml config --quiet
docker compose -f compose.public-demo.yaml up -d --build
docker compose -f compose.public-demo.yaml logs --tail 30 public-demo
docker compose -f compose.public-demo.yaml stop public-demo
```
