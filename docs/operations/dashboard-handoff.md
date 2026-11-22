# 로컬 대시보드 인계와 운영 검증

초기 대시보드 D10의 Mac 재현과 장애·성능 검증 기록이다. 운영 배포·백업 복구·다른 팀원의 독립 실행은 검증 범위에 포함되지 않았다. 현재 서비스와 데이터 갱신은 [팀 서버 운영](project-server.md)을 따르며, 장소별 수집은 [2026-11-22에 종료](project-server.md#d13-정각-인구-수집)했다.

## 준비 조건

- 저장소 루트에서 실행한다. 기존 작업 트리·환경·원본·DB 볼륨을 덮어쓰지 않는다.
- 검증 환경: Python 3.13.5, Microsoft OpenJDK 21.0.9 arm64, Docker Desktop 4.72.0 / Engine 29.4.2 / Compose 5.1.3, PostgreSQL 17, PowerShell 7.6.9. Gradle Wrapper 9.8.2와 Spring Boot 4.0.9는 저장소를 따른다.
- macOS 셸 예시는 Bash다. 가상환경 생성 방식은 기존 선택을 유지한다. `java_home`으로 설치된 JDK 21을 선택하며 시스템 Java 기본값을 바꾸지 않는다.
- 실제 통계 원본은 Git에 없다. [매출](https://data.seoul.go.kr/dataList/OA-15572/F/1/datasetView.do)·[점포](https://data.seoul.go.kr/dataList/OA-15577/F/1/datasetView.do)의 2025년 ZIP과 [경계](https://data.seoul.go.kr/dataList/OA-15560/F/1/datasetView.do)의 2023-10-23 ZIP을 확보한다. 출처·이용 조건을 확인하고 원본은 로컬에 보존한다.

## 환경·DB 준비

```bash
python3 --version
# .python-version의 3.13.5와 일치하는 Python 환경에서 실행
test -d .venv || python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install 'pyshp==3.0.3' 'pyproj==3.7.2' 'shapely==2.1.2'
export JAVA_HOME="$(/usr/libexec/java_home -v 21)"
export GRADLE_USER_HOME="$PWD/workspace/gradle"
```

처음 준비할 때만 아래로 로컬 설정을 생성한다. 비밀번호는 출력하지 않는다. `.env.local`은 셸에서도 읽으므로 사용자 지정 값을 넣을 때는 셸 문법에 맞게 인용한다. 기존 볼륨의 비밀번호는 파일 변경만으로 바뀌지 않는다.

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
import secrets
path = Path('.env.local')
if not path.exists():
    with path.open('x') as file:
        file.write('TRADING_DB_NAME=trading_local\nTRADING_DB_USER=trading\n'
                   'TRADING_DB_PASSWORD=' + secrets.token_hex(24) + '\nTRADING_DB_PORT=55432\n')
    path.chmod(0o600)
PY
set -a
source .env.local
set +a
docker compose --env-file .env.local -f infra/compose.yaml -p trading-local up -d --wait
for schema in schema quarterly_schema population_schema; do
  docker compose --env-file .env.local -f infra/compose.yaml -p trading-local exec -T postgres \
    psql -U "$TRADING_DB_USER" -d "$TRADING_DB_NAME" -v ON_ERROR_STOP=1 < "infra/$schema.sql"
done
export SPRING_DATASOURCE_URL="jdbc:postgresql://127.0.0.1:$TRADING_DB_PORT/$TRADING_DB_NAME"
export SPRING_DATASOURCE_USERNAME="$TRADING_DB_USER"
export SPRING_DATASOURCE_PASSWORD="$TRADING_DB_PASSWORD"
```

DB는 `127.0.0.1:55432`에만 노출된다. `trading-local`과 다른 Compose 프로젝트를 혼동하지 않는다. 아래 적재에는 비어 있거나 같은 D7 입력만 가진 화면용 DB를 사용한다. 테스트는 별도 DB를 사용한다.

## 원본·적재·실행

분기 ZIP을 풀지 않고 `data/raw/seoul-quarter-files/d7-2025-v1/sales.zip`, `stores.zip`으로 둔다. 경계 ZIP은 `data/raw/seoul-trading-areas.zip`에 둔다. [D7 명세](../../evals/d7-quarter-input-v1.json)와 다른 파일은 실패해야 하며 검사를 위해 해시를 바꾸지 않는다. 이 PC의 새 다운로드 시각과 동결된 입력 버전의 수집 시각을 별도 기록한다.

```bash
export D7_QUARTER_DSN="host=127.0.0.1 port=$TRADING_DB_PORT dbname=$TRADING_DB_NAME user=$TRADING_DB_USER password=$TRADING_DB_PASSWORD"
.venv/bin/python -m evals.check_d7_quarter data/raw/seoul-quarter-files/d7-2025-v1 --load
.venv/bin/python -m evals.check_d7_quarter data/raw/seoul-quarter-files/d7-2025-v1
.venv/bin/python scripts/prepare_dashboard_boundaries.py data/raw/seoul-trading-areas.zip data/processed/d9-boundaries.geojson
cd backend
sh gradlew bootJar --no-daemon
java -jar build/libs/backend-0.0.1-SNAPSHOT.jar --spring.profiles.active=dashboard --server.port=8080
```

최초 분기 적재는 신규 16행, 동일 입력 재실행은 신규 0행이어야 한다. 두 번째 명령은 원본과 DB 16행을 읽기 전용으로 대조한다. 서버는 `backend`에서 시작하므로 기본 경계 경로를 읽는다. 다른 디렉터리에서 실행할 때는 `TRADING_BOUNDARIES_FILE`에 GeoJSON 경로를 지정한다. [대시보드](http://127.0.0.1:8080/)를 연다.

인구는 다른 터미널에서 같은 DB 환경변수와 JDK를 설정하고 `backend`에서 아래를 실행한다. 예시의 경로를 본인이 확보한 정상 실행 폴더로 바꾼다. 관측과 수집 시각이 유지되고 동일 관측을 다시 넣으면 `duplicate`여야 한다. 적재 이력은 재실행마다 추가된다.

```bash
java -jar build/libs/backend-0.0.1-SNAPSHOT.jar --population-import-dir=../data/raw/seoul-authenticated-samples/20261119T114157Z-11664ff0
```

이 경로가 다른 PC에 없다면 이용 조건에 맞는 보관본을 확보하거나 [숨김 입력 수집 절차](development.md#d3-현재-인구-표본-수집적재)를 따른다. HTTP 전송 위험과 호출 예산을 확인하기 전 실제 키로 재수집하지 않는다. 대시보드 조회는 키를 요구하지 않는다.

## 중지·재개·장애 확인

서버는 실행한 터미널에서 Ctrl+C로 중지한다. 저장소 루트에서 다음 명령은 해당 DB 컨테이너만 중지·재개하며 볼륨을 보존한다. 서버도 위 실행 명령으로 다시 시작한다. 원본·GeoJSON·동결 입력 명세와 DB 건수·값을 다시 대조한다. `down -v`, 자동 reset·stash, 다른 프로젝트의 컨테이너 중지는 사용하지 않는다.

```bash
docker compose --env-file .env.local -f infra/compose.yaml -p trading-local stop
docker compose --env-file .env.local -f infra/compose.yaml -p trading-local up -d --wait
```

장애 검사는 별도 `.env.d10` / Compose 프로젝트 `trading-d10`, DB `trading_d10`, 포트 `55438`, 서버 포트 `8081`에서 동일 절차로 준비한 뒤 실행한다. 사용 중인 화면용 DB를 장애 실험에 사용하지 않는다.

| 상황 | 확인할 동작 |
| --- | --- |
| 원천 타임아웃·5xx / 429 | 합성 응답으로 최대 2회 요청·1회 재시도, 429는 1회만 요청하고 루프 중단. 실패를 0이나 정상 원본으로 저장하지 않고 기존 DB 조회 유지 |
| DB 중지·재개 / 서버 재시작 | 분기·인구 API가 503 `database_unavailable`, 정적 화면은 200. 재개 후 200·정상값과 테이블 건수·내용 해시 유지 |
| 관측 지연 | 최근·60분 초과·미래·관측 없음이 각각 구분됨. 관측과 수집 시각을 함께 확인하고 이전 값을 현재 관측으로 바꾸지 않음 |

`dashboard` 프로필은 DB 연결 획득 대기 상한을 2초로 설정한다. 이 값은 쿼리 전체·TCP 장애·전체 HTTP 처리의 시간 보장이 아니다. DB가 다시 실행 중인지, 접속 정보와 기존 볼륨 비밀번호가 맞는지 확인한 뒤 재조회한다. 원천 장애는 DB에 저장된 값을 지우지 않으며 60분이 지난 값은 `stale`로 표시된다. 수집기는 다시 시작하기 전 실패 원인·호출 예산을 확인하고 DB 세션 잠금 및 15분 대기를 유지한다.

## 검사와 성능 측정

```bash
.venv/bin/python -m unittest discover -s tests/integration -v
.venv/bin/python -m unittest discover -s analysis/tests -v
.venv/bin/python scripts/check_repository.py
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/test-team-workflow.ps1
git diff --check
```

PostgreSQL 잠금 검사는 별도 테스트 DB를 명시한 데이터소스 환경변수와 `D3_TEST_DB=1`이 필요하다. 설정하지 않은 경우 해당 검사가 건너뛰어지므로 전체 연동 성공으로 기록하지 않는다. `backend`에서 `sh gradlew test --rerun-tasks`를 실행하면 현재 데이터소스 환경을 사용하므로 화면용 DB 대신 테스트 전용 DB를 지정한다. H2 검사는 데이터소스 환경변수를 제거한 별도 셸에서 실행한다.

```bash
.venv/bin/python scripts/benchmark_dashboard.py --base-url http://127.0.0.1:8081 --concurrency 1 --output workspace/d10/benchmark-c1.json
.venv/bin/python scripts/benchmark_dashboard.py --base-url http://127.0.0.1:8081 --concurrency 4 --output workspace/d10/benchmark-c4.json
```

각 명령은 분기·인구 각각 준비 요청 10회 후 100회를 측정한다. 두 명령을 합해 측정 400회·준비 40회다. 클라이언트 캐시 없이 매번 새 TCP 연결을 만들고 HTTP 상태·응답 의미·p50·p95·최대 지연·처리량·오류율과 표본을 JSON에 기록한다. HTTP 200이어도 비교 입력이나 인구 관측이 없으면 실패하며 종료 코드는 1이다. 성공은 코드 0이다. 원천 API 호출이나 DB 쓰기는 하지 않는다.

측정 시 커밋·JDK·DB 이미지/데이터 건수·CPU/메모리·동시 요청 수·별도 부하 유무를 기록한다. D10 수치는 16행·1관측에서의 기준 측정이며 운영 부하 한계·SLO가 아니다. 개선 전후에는 동일 조건으로 반복 측정하고 운영 성능 목표는 별도로 정한다.

## 시연과 인수 기록

1. 2025년 4분기에서 독립문역 1번 추정매출 60,587,754원과 두 상권 지표·참고 경계를 확인한다.
2. 1분기로 바꿔 비교하기를 누른 뒤 51,907,598원으로 바뀌는지 확인한다. 후보 A를 세검정초등학교로 변경해 표·지도 범례가 같은 순서로 바뀌는지 확인한다.
3. 인구 장소가 광화문·덕수궁이며 비교 상권과 별도임을 확인한다. 관측·수집 시각과 신선도 상태를 설명한다. 추정매출을 수익으로 설명하지 않는다.
4. 중지·재개 후 다시 조회하고 원본과 DB 대조를 실행한다. [구현 기록 템플릿](../implementation/TEMPLATE.md)에 PC·버전·입력 해시·명령·종료 코드·실패와 남은 조건을 기록한다.

브라우저 조작 성공과 실제 예비 창업자의 이해도 평가는 구분한다. 팀원의 독립 인수, 장시간 수집, 백업 복구, 배포 및 대규모 부하는 별도 검증 대상이다. [D10 실행 기록](../implementation/2026-11-19-d10-operations.md)
