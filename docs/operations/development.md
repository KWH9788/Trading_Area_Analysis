# 개발 환경 안내

## 현재 상태

분기 통계·인구 수집과 적재, 로컬 PostgreSQL 조회 API와 대시보드가 있습니다. D10에서 기존 Windows 환경과 다른 Mac의 실행·중지·재개를 확인했습니다. 운영 배포는 후속입니다. [macOS 실행·운영](dashboard-handoff.md) · [D10 검증 기록](../implementation/2026-11-19-d10-operations.md) · [Windows 대시보드 실행](#d8d9-api와-대시보드)

## 백엔드와 로컬 DB

기존 검증 환경은 Windows, JDK 23.0.2, Spring Boot 4.0.9, Gradle Wrapper 9.8.2, Docker Desktop 엔진 29.4.3과 PostgreSQL 17 이미지입니다. Java 소스 대상은 21이며 D10에서 macOS의 JDK 21.0.9 실행을 확인했습니다. Gradle Wrapper는 최초 실행 시 네트워크에서 배포본과 의존성을 받습니다. Spring Boot 버전과 Java 호환 범위는 [공식 안내](https://docs.spring.io/spring-boot/4.0/system-requirements.html)를 참고합니다.

저장소 루트에서 `.env.example`을 `.env`로 복사하고 `TRADING_DB_PASSWORD`를 로컬 개발용 값으로 채웁니다. `.env`는 Git 제외 대상입니다. DB 이름·계정도 필요에 따라 정합니다. API 인증키는 여기에 아직 넣지 않습니다.

```powershell
Copy-Item .env.example .env
# .env에서 TRADING_DB_PASSWORD를 입력한 뒤 실행
docker compose --env-file .env -f infra/compose.yaml up -d --wait
docker compose --env-file .env -f infra/compose.yaml exec -T postgres psql -U trading -d trading -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/01-schema.sql
```

위 `psql`의 `trading`은 `.env.example`의 DB 이름·계정을 그대로 사용했을 때의 예시이며 변경했다면 해당 값으로 바꿉니다. DB는 기본적으로 로컬 `127.0.0.1:55432`에만 노출됩니다. 초기화 SQL은 새 볼륨 생성 때 실행되며 위 명령으로 다시 실행해도 기존 `collection_run`을 지우지 않습니다. 스키마 변경 이관·백업·복구는 아직 없습니다. 비밀번호는 이미 생성된 볼륨에 환경변수만 바꾼다고 변경되지 않습니다.

백엔드의 기본 테스트는 메모리 H2에서 `SELECT 1`을 실행합니다. DB 연동을 확인할 때 별도로 Spring 데이터소스 환경변수를 설정합니다. 아래 값은 위 기본 예시를 쓰고 비밀번호를 로컬에 설정했다는 전제입니다. 실제 비밀번호를 저장소나 기록에 남기지 않습니다.

```powershell
cd backend
.\gradlew.bat test
$env:SPRING_DATASOURCE_URL='jdbc:postgresql://127.0.0.1:55432/trading'
$env:SPRING_DATASOURCE_USERNAME='trading'
$env:SPRING_DATASOURCE_PASSWORD=Read-Host '로컬 DB 비밀번호'
.\gradlew.bat test --rerun-tasks
Remove-Item Env:SPRING_DATASOURCE_PASSWORD
cd ..
docker compose --env-file .env -f infra/compose.yaml down
```

`down`은 컨테이너를 중지하지만 데이터 볼륨은 유지합니다. H2 테스트와 PostgreSQL 연동 검사는 서로 다릅니다. 기본 실행은 수집·적재 명령에, 조회 서버는 `dashboard` 프로필에 사용합니다.

### D1 분기 탐색 원본의 표본 적재 (D2 진행 중)

PostgreSQL이 실행 중이고 위 `.env.example`의 계정·DB 이름을 사용한다는 전제입니다. 기존 DB에도 D2 스키마를 별도로 적용할 수 있습니다. 다음 SQL은 기존 내용을 지우지 않고 D2에 필요한 일부 열을 추가하지만, 모든 기존 테이블 구조를 변경하는 범용 마이그레이션은 아닙니다.

```powershell
Get-Content -Raw infra/quarterly_schema.sql | docker compose --env-file .env -f infra/compose.yaml exec -T postgres psql -U trading -d trading -v ON_ERROR_STOP=1
cd backend
$env:SPRING_DATASOURCE_URL='jdbc:postgresql://127.0.0.1:55432/trading'
$env:SPRING_DATASOURCE_USERNAME='trading'
$env:SPRING_DATASOURCE_PASSWORD=Read-Host '로컬 DB 비밀번호'
.\gradlew.bat bootRun --args='--quarterly-probe-dir=../data/raw/seoul-quarter-probes/20261112T041523Z-8d9dfb06'
Remove-Item Env:SPRING_DATASOURCE_PASSWORD
cd ..
docker compose --env-file .env -f infra/compose.yaml exec -T postgres psql -U trading -d trading -c 'SELECT source, quarter, count(*) FROM quarterly_observation GROUP BY source, quarter ORDER BY source, quarter;'
```

경로의 실행 ID는 최초 검증에 사용한 예시이며, 다른 PC에는 원본이 없을 수 있습니다. 그 경우 [분기 표본 존재 확인](#분기-표본-존재-확인)을 실행해 생긴 폴더로 바꿉니다. 인증키가 다시 필요하며 HTTP 노출과 호출량을 확인합니다. 경로는 `data/raw/`에 로컬 보존하고 Git에 넣지 않습니다.

이 명령은 매출·점포와 두 분기·두 상권·커피 업종에 해당하는 8행만 적재합니다. 원본 파일명·SHA-256·탐색 ID·탐색 시작 시각(`collected_at`)과 원본 행 JSON을 저장하며, 조회 대상 밖의 행은 별도 건수로 기록합니다. 개별 페이지 수집 시각은 기록하지 않습니다. 동일한 키와 내용은 중복으로 세고, 같은 키의 내용이 달라지거나 필수 지표가 없으면 전체 트랜잭션을 되돌립니다. `collection_run`은 실행의 성공·부분 성공·실패, 실패 범주와 실패 시점의 처리 시도 건수를 기록합니다. 시도한 삽입은 롤백되므로 실제 저장 건수가 아닙니다. 값 충돌은 `quarterly_observation_conflict`에 두 원본의 실행 ID·페이지 해시로 기록하고 덮어쓰지 않습니다. 충돌은 실행당 최초 1건만 기록하며 원본 보관이 필요합니다. 같은 ID의 `quarterly_import_run`은 성공한 적재의 건수와 알려진 API 호출·재시도 횟수를 기록합니다. 과거 실행에서 기록되지 않은 값은 NULL입니다. 네 조합의 페이지가 원천 총 건수와 맞으면 `pages_read`, 조기 종료한 원본이면 `partial`로 표시합니다. `pages_read`는 원천의 완전성이나 응답 순서 안정성을 보장하지 않습니다. 강제 종료나 DB 연결 실패 시 종료 기록을 쓰지 못할 수 있습니다. 테스트는 반드시 별도 DB에서 실행합니다.

같은 DB에 같은 실행 ID로 최초 저장된 8행을 원본 페이지 해시·행 전체와 읽기 전용으로 대조하려면, 위 환경 변수를 설정한 `backend` 폴더에서 다음을 실행합니다. 이미 같은 값이 다른 실행 ID로 저장돼 새 실행이 중복 처리된 경우에는 최초 저장된 실행 폴더를 지정해야 합니다.

```powershell
.\gradlew.bat bootRun --args='--quarterly-verify-dir=../data/raw/seoul-quarter-probes/20261116T103443Z-60c596c8'
```

8행 모두 일치하면 `Verified stored observations: 8`과 종료 코드 0을 출력합니다. 누락·변경·해시 불일치는 실패합니다. 적재와 대조 옵션을 동시에 지정하지 않습니다.

### D3 현재 인구 표본 수집·적재

초기 표본을 재현할 때 사용하는 절차입니다. [팀 서버의 장소별 수집은 종료](project-server.md#d13-정각-인구-수집)했습니다. 현재 지도용 인구는 [250m 행정동 생활인구](project-server.md#행정동-생활인구-일별-갱신)를 사용합니다.

`POI009` 한 장소만 수집합니다. 비밀키가 HTTP로 암호화되지 않은 채 전송되므로 위험을 이해하고 신뢰할 수 있는 네트워크에서만 실행합니다. 수집기 1회 실행은 일시 오류 재시도를 포함해 최대 2회 요청하며 429는 재시도하지 않습니다. 입력 중 인증키는 표시되지 않으며 채팅이나 명령줄에 넣지 않습니다.

#### Windows에서 처음부터 반복 수집 실행

Docker Desktop을 실행하고 저장소 루트에서 PowerShell을 사용합니다. 기존 `.env`와 `.venv`는 덮어쓰지 않습니다. `.env`가 없다면 아래 첫 명령으로 만든 뒤 메모장에서 `TRADING_DB_PASSWORD=`에 로컬 DB 비밀번호를 설정하고 저장합니다. 이미 만든 DB 볼륨의 비밀번호는 `.env`만 바꿔서는 바뀌지 않습니다.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
if (-not (Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install 'psycopg[binary]==3.3.9'
docker compose --env-file .env -f infra/compose.yaml up -d --wait
docker compose --env-file .env -f infra/compose.yaml exec -T postgres psql -U trading -d trading -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/01-schema.sql
Get-Content -Raw infra/population_schema.sql | docker compose --env-file .env -f infra/compose.yaml exec -T postgres psql -U trading -d trading -v ON_ERROR_STOP=1
Set-Item -Path Env:SPRING_DATASOURCE_URL -Value 'jdbc:postgresql://127.0.0.1:55432/trading'
Set-Item -Path Env:SPRING_DATASOURCE_USERNAME -Value 'trading'
Set-Item -Path Env:SPRING_DATASOURCE_PASSWORD -Value ([System.Net.NetworkCredential]::new('', (Read-Host 'DB 비밀번호' -AsSecureString)).Password)
.\.venv\Scripts\python.exe scripts/run_population_loop.py --acknowledge-http
```

이 예시는 `.env.example`의 DB 이름·계정·포트를 그대로 쓸 때입니다. 바꿨다면 DB 명령과 환경변수의 값도 맞춰야 합니다. 마지막 명령에서 서울시 인증키를 입력하면 글자는 표시되지 않습니다. 기존 로컬 원본이 있으면 먼저 DB 이력과 대조하고, 새로 적재한 직후에는 15분을 기다릴 수 있습니다. 이후 수집 결과가 표시되며 `Ctrl+C`로 중단합니다. 같은 PowerShell에서 `cd backend` 후 `.\gradlew.bat bootRun --args='--population-status'`로 상태를 확인하고 `cd ..`로 돌아옵니다. `Remove-Item Env:SPRING_DATASOURCE_PASSWORD`는 이 PowerShell 세션에서 DB 비밀번호를 제거합니다. Docker를 종료할 때 `docker compose --env-file .env -f infra/compose.yaml down`은 볼륨을 보존합니다.

```powershell
python scripts/collect_population_snapshot.py --acknowledge-http
```

정상 응답은 `data/raw/seoul-population-snapshots/실행ID/`에 저장됩니다. 기존 2026-11-12 실제 표본도 사용할 수 있으나 현재 인구가 아닙니다. 아래는 위 백엔드·DB 준비를 마치고 `.env.example`의 DB 이름·계정을 사용한다고 가정한 명령입니다. 기존 DB에도 기본 `infra/schema.sql`을 먼저 적용해야 합니다.

```powershell
Get-Content -Raw infra/population_schema.sql | docker compose --env-file .env -f infra/compose.yaml exec -T postgres psql -U trading -d trading -v ON_ERROR_STOP=1
cd backend
$env:SPRING_DATASOURCE_URL='jdbc:postgresql://127.0.0.1:55432/trading'
$env:SPRING_DATASOURCE_USERNAME='trading'
$env:SPRING_DATASOURCE_PASSWORD=Read-Host '로컬 DB 비밀번호'
.\gradlew.bat bootRun --args='--population-import-dir=../data/raw/seoul-authenticated-samples/20261112T040954Z-0fe547ff'
cd ..
```

새로 받은 자료는 마지막 명령의 디렉터리를 `../data/raw/seoul-population-snapshots/실행ID`로 바꿉니다. `inserted`는 새 관측, `duplicate`는 이미 저장된 같은 관측입니다. 과거 표본의 수집 시각은 당시 실행 시작 시각을 근사값으로 사용합니다. 같은 장소·관측 시각의 범위가 다르면 기존 값을 덮어쓰지 않습니다.

DB에 기록된 관측 시각과 적재된 응답의 수집 시각을 따로 확인할 수 있습니다. 다음 값은 DB에 적재된 응답에 한하며 DB 적재에 실패한 별도 수집은 포함하지 않습니다.

```powershell
docker compose --env-file .env -f infra/compose.yaml exec -T postgres psql -U trading -d trading -c 'SELECT area_code, observed_at, population_min, population_max FROM population_observation ORDER BY observed_at DESC;'
docker compose --env-file .env -f infra/compose.yaml exec -T postgres psql -U trading -d trading -c 'SELECT MAX(collected_at) AS latest_imported_response FROM population_import_run;'
```

위 DB 환경변수를 설정한 `backend` 폴더에서 `.\gradlew.bat bootRun --args='--population-status'`를 실행하면 가장 최근 관측의 추정 범위와 시각, 관측 후 경과 초, DB에 적재된 마지막 응답의 수집 시각을 따로 보여줍니다. 시각은 UTC입니다. 임시 프로젝트 기준으로 `within_window`는 60분 이내, `stale`은 60분 초과, `future_time`은 관측 시각이 미래인 경우입니다. 이는 서울시의 신선도 보증이 아닙니다. DB에 적재되지 않은 수집과 API 자체의 현재 상태를 나타내지는 않습니다.

15분 간격의 포그라운드 반복 수집은 위 DB 환경변수를 설정한 PowerShell에서 프로젝트 루트로 돌아온 뒤 실행합니다. 먼저 선택한 Python 환경에 PostgreSQL 드라이버를 설치합니다. 가상환경 활성화는 선택 사항이며 아래 명령은 활성 환경에 설치합니다.

```powershell
python -m pip install 'psycopg[binary]==3.3.9'
python scripts/run_population_loop.py --acknowledge-http
```

같은 DB에 연결한 반복 수집기끼리 PostgreSQL 잠금으로 중복 실행을 막고, DB 연결 실패를 감지하면 중지합니다. 잠금은 동일 DB의 이 수집기에만 적용되며 수동 단건 요청이나 다른 DB를 막지 않습니다. 네트워크가 끊어지는 순간 이미 진행 중인 요청은 겹칠 수 있습니다. 재시작 시 마지막 DB 저장 후 15분이 지나지 않았다면 DB 시계를 기준으로 남은 시간을 기다립니다. 과거 데이터처럼 DB 저장 시각이 없는 기록은 수집 시각을 대신 사용합니다. DB에 아직 적재되지 않은 로컬 원본은 먼저 재적재하고, 이 과정이 실패하면 새 API 요청을 보류합니다. DB가 복원됐을 때도 로컬 표시가 아니라 실제 DB 기록과 원본 해시를 비교합니다.

하루 약 192회는 1장소, 15분 간격, 회당 최대 2회라는 연속 실행의 단순 추정이며 서울시 허용 한도나 프로그램의 일일 상한이 아닙니다. 실패 후 반복적인 수동 재시작이나 별도 단건 요청은 이 추정을 초과할 수 있습니다. 429·유효하지 않은 응답이면 반복을 중단합니다. `Ctrl+C`로 종료하며 키는 프로세스 메모리에만 보관합니다. PC가 꺼지거나 창이 닫히면 멈추고 재시작 시 키가 다시 필요합니다. 물리적으로 다른 PC에서의 인계와 실제 장시간 운영은 아직 확인하지 않았습니다. 이전 PC의 미적재 원본은 새 PC에서 자동 접근할 수 없으므로 별도 보관·전달이 필요합니다. 원본과 DB 이력은 자동 삭제하지 않습니다.

검증이 끝나면 현재 PowerShell 세션의 비밀번호 변수를 지울 수 있습니다.

```powershell
Remove-Item Env:SPRING_DATASOURCE_PASSWORD
```

## 분석용 Python (Windows PowerShell)

Python 기준 버전은 루트 `.python-version`의 **3.13.5**입니다. 사용자가 선택한 방식으로 가상환경을 생성·활성화한 뒤 저장소 루트에서 실행합니다.

```powershell
python --version
python -m pip install -r requirements.txt
python -m jupyterlab --ServerApp.root_dir=. analysis/notebooks/start_eda.ipynb
```

첫 명령으로 활성 환경 버전이 기준과 일치하는지 확인합니다. 직접 의존성은 `requirements.txt`에 기록되어 있으며 하위 의존성까지 고정한 잠금 파일은 아닙니다.

실제 자료를 읽으려면 [D4 입력 명세](../../evals/d4-input-v1.json)의 분기 실행 폴더 하나와 인구 실행 폴더 네 개를 이용 조건을 충족하는 방식으로 확보하고, 상대 경로를 유지해 `data/raw/` 아래에 둡니다. 분기는 `seoul-quarter-probes/<run>`, 인구는 각 항목의 `<folder>/<run>`입니다. Git에는 이 폴더들이 없습니다. 로더는 보관 파일을 읽고 해시를 대조하므로 API 키와 DB 연결 없이 실행됩니다.

브라우저에서 Python 3 커널을 선택하고 **Run → Run All Cells**를 실행합니다. `d4-input-v1` 분기 **8행**, 인구 **4행**을 확인합니다. 로딩 오류가 나면 파일 위치·읽기 권한을 확인하고 해시가 다르면 D4 보관본을 복원합니다. 필터에 해당하는 행이 없으면 빈 표가 반환됩니다. 종료할 때는 실행한 PowerShell 창에서 Ctrl+C를 누르고, 확인 메시지가 나오면 `y`를 입력합니다.

로더 동작은 저장소 루트에서 `python -m unittest discover -s analysis/tests -v`로 검사할 수 있습니다. 노트북을 새 커널에서 실행하려면 `python -m nbconvert --to notebook --execute --output-dir workspace analysis/notebooks/start_eda.ipynb`를 사용합니다. 결과 노트북은 로컬에 보관합니다.

노트북은 `analysis/notebooks/`, 재사용 코드는 `analysis/src/`, 계산 검증은 `analysis/tests/`에 둡니다. 입력은 로컬 `data/`, 결과는 로컬 `workspace/`에 저장합니다. 노트북 커밋 전 출력에 원본 데이터·개인정보·비밀정보·생성물이 남지 않도록 정리합니다.

## 변경 확인

### 서울시 공개 API 샘플 수집

저장소 루트에서 Python으로 실행합니다. 인증키 설정 없이 공개 `sample` 키만 사용합니다.

```powershell
python scripts/collect_public_samples.py
python -m unittest discover -s tests/integration -p test_public_samples.py -v
```

매번 `data/raw/seoul-public-samples/` 아래 새로운 실행 폴더에 성공한 원본 JSON과 `run.json` 실행 시각·소스·건수·성공/실패를 기록합니다. 원본과 생성물은 Git에서 제외합니다. 하나라도 실패하면 종료 코드 1을 반환하며, 성공한 다른 원본과 실패 이유는 보존합니다. 결과 코드·표본 행·인구 장소 확인은 전체 데이터 품질 검사가 아닙니다.

샘플 응답은 요청한 장소를 확인하는 데 사용할 수 없고, 조회 범위는 원천의 공개 샘플 제한을 따릅니다. 원천이 안내한 HTTP를 사용하므로 이 명령에 실제 인증키를 넣을 수 없게 했습니다. 운영 인증키로 대상 상권·기간을 수집하는 기능은 아직 없습니다. [조사 기록](../implementation/2026-11-11-d1-source-investigation.md)을 확인합니다.

### 실제 인증키로 소량 확인 (선택)

D1의 초기 원천 확인을 재현하는 절차입니다. 운영에 쓰는 원천과 갱신 절차는 [팀 서버 운영](project-server.md#행정동-생활인구-일별-갱신)을 따릅니다.

서울시의 안내에 따르면 실시간 도시데이터 API는 HTTPS를 제공하지 않아 아래 명령의 인증키는 네트워크 구간에서 암호화되지 않습니다. 키 노출 위험을 이해하고 직접 선택할 때만 신뢰할 수 있는 네트워크에서 실행합니다. 환경 변수나 파일에는 키를 쓰지 않고 터미널에서 숨김 입력받습니다. 명령줄에 키 값을 붙이지 않습니다.

```powershell
python scripts/collect_authenticated_sample.py --acknowledge-http
```

매출·점포 각 1행과 인구 장소 `POI009`를 각각 한 번 요청하고, 성공 응답과 실패 상태를 `data/raw/seoul-authenticated-samples/` 아래 별도 실행 폴더에 기록합니다. 오류 메시지와 URL은 기록하지 않습니다. 실제 키가 응답에 포함되면 원본을 저장하지 않습니다. 세 요청 중 하나라도 실패하면 종료 코드 1입니다. 인구 응답 코드가 `POI009`가 아니면 실패로 처리합니다. 이 명령은 원하는 상권·분기 필터, 페이징, DB 적재 또는 자동 재시도를 제공하지 않습니다. 2026-11-12 세 원천의 실제 소량 요청 결과는 [구현 기록](../implementation/2026-11-11-d1-source-investigation.md)에 있습니다.

### 분기 표본 존재 확인

HTTP로 실제 키가 암호화 없이 전송되는 위험을 수용할 때만 다음 명령을 실행합니다. 2025년 1·2분기의 상권 코드 `3110002`, `3110003`과 커피·음료 `CS100010`을 임시 표본으로 탐색합니다. 이 조합은 아직 원천에서 확인되지 않았으며, 인구 장소와 연결하지 않습니다.

```powershell
python scripts/probe_quarter_samples.py --acknowledge-http
```

매출·점포 각 분기별로 한 페이지 최대 1,000행, 최대 30페이지까지 요청하므로 **최대 120회 호출**합니다. 두 표본이 모두 확인되면 해당 분기 탐색은 멈춥니다. `targets_found`는 두 행을 찾았다는 의미이며 조기 종료 시 전체 분기의 완전성이나 중복 부재를 보장하지 않습니다. `targets_missing`은 수신한 전체 페이지에서 찾지 못한 경우, `page_limit`은 30페이지를 읽었으나 미확인인 경우입니다. 오류·반복 페이지는 `failed`입니다. 원본 페이지와 조건·시각·결과는 Git 제외 `data/raw/seoul-quarter-probes/`에 기록합니다. 2026-11-12 실제 조회에서 네 조합의 대상 행을 찾았습니다. 자세한 범위는 [구현 기록](../implementation/2026-11-11-d1-source-investigation.md)을 확인합니다.

### 전체 분기 페이지 확인 (D2 진행 중)

위와 같은 실제 키·HTTP 조건으로, 각 분기의 마지막 페이지까지 계속 조회하려면 아래 명령을 사용합니다. **재시도를 포함해 총 220회 호출, 각 원천·분기당 100페이지가 상한**입니다. 타임아웃·연결 오류·HTTP 5xx에 한해 한 번 재시도하며 1초 대기합니다. HTTP 429와 API 오류 응답은 재시도하지 않습니다. 이전에 관측된 총 행 수를 기준으로 재시도 없이 약 198회가 예상되지만 실제 건수는 변할 수 있고 인증키별 일일·시간당 한도는 미확인입니다.

```powershell
python scripts/probe_quarter_samples.py --acknowledge-http --full-scan
```

호출 예산이 소진되면 `call_budget_exhausted`, 페이지 상한에 도달하면 `page_limit`으로 남기고 미완료로 처리합니다. 첫 페이지의 원천 `INFO-200`은 데이터 없음으로 기록하며 0으로 바꾸지 않습니다. 요청 실패·페이지 반복·원천 총 건수 변경은 실패로 표시합니다. 실행 중 호출·재시도 수와 페이지별 원본·중간 상태를 보관하지만, 중단 후 기존 페이지부터 자동 재개하지는 않습니다. 재처리는 새 실행으로 처음부터 진행하며 호출 예산을 다시 소비합니다. 2026-11-16 실제 키로 198페이지를 받았고 네 조합의 총 건수와 일치했습니다. DB에는 선택한 8개 표본만 적재합니다. 아래 검사는 확보한 원본의 후보 키 중복을 확인하나 원천 자체의 누락이나 응답 순서 안정성은 보증하지 않습니다.

중단·실패한 실행을 이전 페이지와 비교하며 재처리하려면 아래 경로를 해당 실행 폴더로 바꿉니다.

```powershell
python scripts/probe_quarter_samples.py --acknowledge-http --full-scan --restart-from data/raw/seoul-quarter-probes/이전실행ID
```

기존 폴더를 수정하지 않고 처음부터 다시 요청해 새 실행을 생성합니다. 이전에 저장된 페이지는 새 응답과 바이트 단위로 비교하며 다르면 해당 조합은 `restart_source_changed`로 실패합니다. 새 실행은 최대 220회 호출 예산을 다시 사용하고 키를 다시 입력받습니다. 마지막 페이지부터 이어받는 기능은 아니며, 실 API 재처리는 추가 인증과 호출이 필요해 합성 응답으로만 검증했습니다. 각 새 수집 이력에는 검증·저장한 페이지의 읽은 행과 대상 외 행도 기록합니다.

### 저장된 분기 원본 검사

```powershell
python evals/check_quarter_raw.py data/raw/seoul-quarter-probes/20261116T103443Z-60c596c8
```

네 원천·분기 조합의 페이지 수와 행 수, 후보 키 중복, 필수 코드와 선택 지표, 점포 합계를 검사합니다. 0은 별도로 세며 결측으로 바꾸지 않습니다. 종료 코드 0은 이 제한된 검사 통과, 1은 검사 조건 불일치, 2는 입력 파일이나 형식 오류입니다. 결과에 원본 페이지별 내용을 노출하지 않는 실행 기록 및 페이지 묶음 해시가 포함됩니다. 원천이 누락 없이 제공됐는지, 키가 모든 시점에 유일한지는 이 검사로 보증할 수 없습니다.

```powershell
git diff --check
git status --short
```

관련 기능을 구현할 때 실제 빌드·테스트·실행·종료 명령과 확인한 버전을 이 문서 또는 별도 운영 문서에 추가합니다. 합성 데이터 기반 검사와 실제 API 검사를 구분하고 호출량 및 인증 조건을 기록합니다.

## D7 분기 비교 입력 적재와 대조

[서울시 추정매출-상권](https://data.seoul.go.kr/dataList/OA-15572/F/1/datasetView.do)과 [점포-상권](https://data.seoul.go.kr/dataList/OA-15577/F/1/datasetView.do)의 2025년 ZIP 파일을 각각 내려받습니다. 공공누리 1유형에 따라 출처를 표시합니다. ZIP을 풀지 않고 `data/raw/seoul-quarter-files/d7-2025-v1/`에 각각 `sales.zip`, `stores.zip`으로 둡니다. [입력 버전](../../evals/d7-quarter-input-v1.json)의 SHA-256과 다른 파일은 검증에 실패합니다. 파일이 개정됐으면 보관본을 확보하거나 새 입력 버전으로 다시 검증합니다.

저장소 루트에서 `requirements.txt` 의존성이 설치된 Python 3.13 환경을 사용합니다. `.env.example`을 `.env.d7`로 복사해 별도 로컬 DB 비밀번호를 설정하고, 이름을 `trading_d7`, 포트를 `55437`로 지정합니다. 아래 `-U trading`은 예시의 DB 사용자를 그대로 쓸 때의 값입니다. 이 Compose 프로젝트는 독립 볼륨을 사용합니다.

```powershell
docker compose --env-file .env.d7 -f infra/compose.yaml -p trading-d7 up -d --wait
Get-Content -Raw infra/quarterly_schema.sql | docker compose --env-file .env.d7 -f infra/compose.yaml -p trading-d7 exec -T postgres psql -U trading -d trading_d7 -v ON_ERROR_STOP=1
```

`D7_QUARTER_DSN`에 D7 전용 DB의 Psycopg 연결 정보를 지정합니다. 비밀번호는 로컬 환경에서 관리합니다. 적재 전에는 기존 API 표본과 충돌할 수 있으므로 전용 DB인지 확인합니다.

```powershell
python -m evals.check_d7_quarter data/raw/seoul-quarter-files/d7-2025-v1 --load
python -m evals.check_d7_quarter data/raw/seoul-quarter-files/d7-2025-v1
docker compose --env-file .env.d7 -f infra/compose.yaml -p trading-d7 stop
```

첫 명령은 새 DB에서 `inserted: 16`, 같은 입력 재실행에서 `inserted: 0`을 반환합니다. 두 번째 명령은 읽기 전용으로 원본과 DB의 16행을 대조합니다. 코드 0은 통과, 1은 입력 또는 DB 검증 실패입니다. `stop`은 수집 파일과 DB 볼륨을 보존합니다. [검증 결과](../implementation/2026-11-19-d6-d7-comparison-input.md)

## D8·D9 API와 대시보드

초기 두 상권 비교 화면의 재현 절차입니다. 현재 발표 화면은 [행정동 비교 검증 화면](#행정동-비교-검증-화면)을 따릅니다.

저장소 루트에서 [D7 전용 PostgreSQL과 분기 16행](#d7-분기-비교-입력-적재와-대조)을 먼저 준비합니다. 아래 예시는 `.env.d7`에 DB 이름 `trading_d7`, 계정 `trading`, 포트 `55437`과 현지 비밀번호를 설정한 경우입니다. 기존 볼륨의 비밀번호를 사용합니다. 이 화면을 조회하는 데 서울시 API 키는 필요하지 않습니다.

```powershell
docker compose --env-file .env.d7 -f infra/compose.yaml -p trading-d7 up -d --wait
Get-Content -Raw infra/population_schema.sql | docker compose --env-file .env.d7 -f infra/compose.yaml -p trading-d7 exec -T postgres psql -U trading -d trading_d7 -v ON_ERROR_STOP=1
$dashboardDb = Get-Content -Raw .env.d7 | ConvertFrom-StringData
$env:SPRING_DATASOURCE_URL = 'jdbc:postgresql://127.0.0.1:55437/trading_d7'
$env:SPRING_DATASOURCE_USERNAME = $dashboardDb.TRADING_DB_USER
$env:SPRING_DATASOURCE_PASSWORD = $dashboardDb.TRADING_DB_PASSWORD
Set-Location backend
.\gradlew.bat bootJar
java -jar build/libs/backend-0.0.1-SNAPSHOT.jar --population-import-dir=../data/raw/seoul-population-snapshots/20261117T131145Z-3c1555bf
java -jar build/libs/backend-0.0.1-SNAPSHOT.jar --spring.profiles.active=dashboard --server.port=8080
```

인구 적재 명령은 [D4 입력 명세](../../evals/d4-input-v1.json)에 있는 보관 파일을 확보했을 때 실행합니다. 보관된 다른 관측도 같은 방법으로 넣을 수 있습니다. 인구 스키마만 있고 관측이 없으면 화면에 `관측 없음`이 표시됩니다. 위 예시 관측은 과거 값으로 표시됩니다. 서버는 Ctrl+C로 중지합니다.

### 상권 경계 준비

서울 열린데이터광장의 [영역-상권 파일](https://data.seoul.go.kr/dataList/OA-15560/F/1/datasetView.do)에서 2023-10-23 ZIP을 내려받아 Git 제외 경로 `data/raw/seoul-trading-areas.zip`에 둡니다. 저장소 루트의 Python 3.13 환경에서 실행합니다.

```powershell
python -m pip install 'pyshp==3.0.3' 'pyproj==3.7.2' 'shapely==2.1.2'
python scripts/prepare_dashboard_boundaries.py data/raw/seoul-trading-areas.zip data/processed/d9-boundaries.geojson
```

성공하면 `3110002`와 `3110003`의 좌표 범위가 출력됩니다. 서버를 `backend`에서 시작하면 기본 경로를 읽습니다. 다른 디렉터리에서 시작한다면 `TRADING_BOUNDARIES_FILE`에 생성된 GeoJSON의 절대 경로를 지정합니다. 파일이 없어도 API와 지표는 조회할 수 있습니다.

### 결과 확인

브라우저에서 [로컬 대시보드](http://127.0.0.1:8080/)를 열고 기준 분기를 1분기로 변경한 뒤 **비교하기**를 누릅니다. 독립문역 1번의 추정매출액이 4분기 60,587,754원에서 1분기 51,907,598원으로 바뀝니다. 상권 순서를 바꾸면 표와 지도 범례가 같은 순서로 바뀝니다. 인구 카드는 광화문·덕수궁의 관측·수집 시각과 상태를 따로 표시합니다. [API 명세](../api/dashboard-api.md)

```powershell
Invoke-RestMethod 'http://127.0.0.1:8080/api/comparison?quarter=20254&industry=CS100010&area=3110002&area=3110003'
Invoke-RestMethod 'http://127.0.0.1:8080/api/population?place=POI009'
Invoke-RestMethod 'http://127.0.0.1:8080/api/boundaries'
```

## D12 가게 목록 수집과 조회

저장소 루트의 Python 3.13에 `requirements.txt`를 설치하고 [상권 경계](#상권-경계-준비)를 준비합니다. 로컬 PostgreSQL에 기본 `infra/schema.sql`과 D12 스키마를 적용합니다. 아래는 기존 D7 로컬 DB 예시입니다. 팀 서버는 [서버 운영](project-server.md#d12-가게-목록-배포-준비)을 따릅니다.

```powershell
Get-Content -Raw infra/store_schema.sql | docker compose --env-file .env.d7 -f infra/compose.yaml -p trading-d7 exec -T postgres psql -U trading -d trading_d7 -v ON_ERROR_STOP=1
$d12Db = Get-Content -Raw .env.d7 | ConvertFrom-StringData
$d12Password = [Uri]::EscapeDataString($d12Db.TRADING_DB_PASSWORD)
$env:D12_STORE_DSN = 'postgresql://trading:' + $d12Password + '@127.0.0.1:55437/trading_d7'
python -m scripts.collect_store_list --area 3110002
python -m scripts.collect_store_list --area 3110003
```

[공공데이터포털 공단 API](https://www.data.go.kr/data/15012005/openapi.do) 활용 승인을 받은 일반 인증키(Decoding)를 숨김 프롬프트에 입력합니다. 자동 실행은 로컬 비밀 관리에서 `SEMAS_SERVICE_KEY`를 프로세스에 주입할 수 있습니다. 사각형 조회는 HTTPS로 상권당 페이지 100행, 최대 30회, 요청 제한 시간 20초를 사용합니다. 자동 재시도는 하지 않습니다. 공식 계정 조건과 실제 허용량을 확인한 뒤 실행합니다. 원본 페이지는 `data/raw/semas-store-lists/<실행 ID>/`에 보존합니다.

종료 코드 0은 성공입니다. 실패는 1과 상태 분류를 반환합니다. 중단·실패한 실행은 마지막 성공 목록을 보존합니다. 강제 종료나 DB 연결 실패로 실행 이력이 `running`에 남으면 다음 실행이 상권 잠금을 얻은 뒤 `interrupted`로 마감합니다.

[대시보드 API](#d8d9-api와-대시보드)를 기동한 후 다른 PowerShell에서 목록을 조회합니다.

```powershell
$stores = Invoke-RestMethod 'http://127.0.0.1:8080/api/stores?area=3110002'
$stores.snapshot
$stores.latestAttempt
$stores.stores.Count
```

수집 출력과 조회의 `snapshot.runId`·건수를 대조합니다. `sourceCount`는 `storeCount + unmappedCount + outsideCount`와 같아야 하며 목록 길이는 `storeCount`와 같아야 합니다. 같은 입력의 재수집에서 상가업소번호가 중복되지 않는지도 확인합니다. [응답의 상태와 좌표 기준](../api/dashboard-api.md#상권별-가게-목록)

## 협업 환경

D11의 DB·API 호출 없는 기초통계 노트북·명령 실행은 [분석 실행·재현 안내](d11-analysis.md)를 따릅니다. D4 시작 노트북과 D7 기반 D11 입력을 구분합니다.

저장소 검사·GitHub CLI 준비·CI·브랜치 운영은 [팀 Git 운영](team-github.md), 개인 도구 연결은 [스킬·플러그인 기준](../agent-guidelines/skills-and-plugins.md)을 따릅니다.

CI의 Linux 실행 환경은 `ubuntu-24.04`로 고정합니다. 초기 실행에서 `ubuntu-latest`가 Ubuntu 26.04를 선택해 기준 Python 3.13.5를 찾지 못했으므로, Python 기준 버전을 유지하며 실행 환경을 명시했습니다.

## 다년 커피·음료 인과 검증 자료 점검

[입력 명세](../../evals/coffee-history-v1.json)에 있는 두 서울시 공개 자료 페이지의 파일 탭에서 2023~2025년 추정매출 및 점포 ZIP을 준비한다. ZIP의 압축을 풀지 않고 명세의 `file` 경로대로 저장소의 `data/raw/seoul-quarter-files/` 아래에 둔다. 기존 D7 ZIP이 있으면 2025년 자료에 재사용한다. 실습 노트북이 파일을 읽을 때 해시를 대조한다.

저장소 루트에서 분석용 Python 환경을 활성화한 다음 [실습 노트북](../../analysis/notebooks/coffee_causal_readiness.ipynb)을 연다.

```sh
python -m jupyterlab analysis/notebooks/coffee_causal_readiness.ipynb
```

새 커널에서 모든 셀을 실행한다. 표본 확인 셀의 `start`를 `20231`로 바꾸거나 `scope`를 `candidates`로 바꿔 다시 실행한다. 생성 그림은 `workspace/coffee-causal-readiness/`에서 확인한다. [그림 해설과 집계 결과](../analysis/coffee-causal-readiness.md)

## 커피·음료 상권 경계와 기간 대조

[다년 분기 ZIP](#다년-커피음료-인과-검증-자료-점검)과 [2023-10-23 상권 경계 ZIP](#상권-경계-준비)을 준비한다. [경계 입력 명세](../../evals/coffee-boundary-v1.json)의 v3·v4 PDF 링크에서 파일을 받아 명세의 `file` 경로에 맞춰 `data/raw/` 아래에 둔다.

분석 환경에서 저장소 루트 기준으로 실행한다. 앞서 상권 경계를 준비하면서 설치한 패키지는 재사용한다.

```sh
python -m pip install 'pypdf==6.10.2' 'pyshp==3.0.3' 'pyproj==3.7.2'
python -m jupyterlab analysis/notebooks/coffee_boundary_audit.ipynb
```

새 커널에서 모든 셀을 실행한다. `version`을 `v3`로 바꾸거나 `start`를 `20231`로 바꾼 뒤 기간 선택 셀부터 다시 실행해 상권 수를 비교한다. 새 커널에서 자동 실행할 때는 다음 명령을 쓴다.

```sh
python -m nbconvert --to notebook --execute --output-dir workspace/coffee-boundary-audit analysis/notebooks/coffee_boundary_audit.ipynb
```

생성된 그림, 경계 목록 비교 CSV, 분기별 점검·후보 CSV는 `workspace/coffee-boundary-audit/`에 있다. [판정 기준과 그림 해설](../analysis/coffee-boundary-audit.md)

## 커피·음료 매출 지표 후보 탐색

[다년 분기 ZIP](#다년-커피음료-인과-검증-자료-점검)을 준비한다. 후보 탐색 노트북의 생활인구 입력은 [팀 서버 집계](project-server.md#후보-탐색용-행정동-생활인구-집계)에서 만든다. 후보 선별 노트북에는 분기 ZIP만 필요하다. 한글 차트 글꼴을 설치하고 저장소 루트에서 분석용 환경을 활성화한다.

```sh
python -m jupyterlab analysis/notebooks/coffee_indicator_screening.ipynb analysis/notebooks/coffee_indicator_selection.ipynb
```

새 커널에서 모든 셀을 실행한다. 탐색에서는 `result_years`를 `(2025,)`로 바꾸고, 선별에서는 `sales_quantile`을 `0.75`로 바꿔 표본과 관련성을 대조한다. 일괄 실행은 아래 명령을 사용한다.

```sh
python -m nbconvert --to notebook --execute --output-dir workspace/coffee-indicator-screening analysis/notebooks/coffee_indicator_screening.ipynb analysis/notebooks/coffee_indicator_selection.ipynb
```

실행된 노트북과 관측 범위·분포·관련성 그림은 `workspace/coffee-indicator-screening/`에 저장된다. [후보별 판정과 재검토 조건](../analysis/coffee-indicator-screening.md)

## 커피·음료 방문 수요와 접근성 자료 점검

[분기 원본 ZIP](#다년-커피음료-인과-검증-자료-점검)과 [상권 목록 v4 및 경계 점검용 Python 환경](#커피음료-상권-경계와-기간-대조)을 준비한다. [길단위인구·집객시설 입력 명세](../../evals/coffee-demand-access-v1.json)의 `download` 링크에서 공개 표 전체 CSV 2개를 받는다. 파일은 변환하지 않고 명세의 `file` 경로에 맞춰 `data/raw/` 아래에 둔다. 노트북이 파일 해시와 행 수를 확인한다. 이후 재다운로드에서 해시가 다르면 새 입력 버전으로 기록하고 결과를 대조한다. 차트에는 한글 글꼴이 필요하다.

저장소 루트에서 분석 환경을 활성화한 뒤 [실습 노트북](../../analysis/notebooks/coffee_demand_access.ipynb)을 연다.

```sh
python -m jupyterlab analysis/notebooks/coffee_demand_access.ipynb
python -m nbconvert --to notebook --execute --output-dir workspace/coffee-demand-access analysis/notebooks/coffee_demand_access.ipynb
```

새 커널에서 모든 셀을 실행한다. `years`를 `('2025',)`로 바꾸고 `focus`를 `'bus'` 또는 `'subway'`로 바꿔 표와 그림을 대조한다. 실행 노트북·표·그림은 `workspace/coffee-demand-access/`에 저장된다. [상권 키 대조와 지표 판정](../analysis/coffee-demand-access.md)

## 커피·음료 매출 후보군 선별

[다년 분기 자료 입력](#다년-커피음료-인과-검증-자료-점검) 중 2024·2025년 추정매출 ZIP이 필요하다. 원본 해시는 기존 입력 명세로 확인한다. 한글 차트 글꼴을 설치하고 저장소 루트에서 분석 환경을 활성화한다.

```sh
python -m jupyterlab analysis/notebooks/coffee_sector_demand_screening.ipynb analysis/notebooks/coffee_candidate_selection.ipynb
python -m nbconvert --to notebook --execute --output-dir workspace/coffee-candidate-selection analysis/notebooks/coffee_sector_demand_screening.ipynb analysis/notebooks/coffee_candidate_selection.ipynb
```

탐색 노트북에서 `years`를 `(2025,)`로 바꾸고, 선별 노트북에서 `focus_sample`을 `'한식 포함'` 또는 `'네 분기 공통'`으로 바꿔 결과를 대조한다. 실행 노트북·표·그림은 `workspace/coffee-candidate-selection/`에 남는다. [선별 결과와 비교 조건](../analysis/coffee-candidate-selection.md)

## 상권콕 1단계 후보지 비교 실습

[D7 2025년 매출·점포 ZIP](#d7-분기-비교-입력-적재와-대조)과 [상권 경계 점검](#커피음료-상권-경계와-기간-대조)의 v4 PDF·참고 도형 ZIP을 준비한다. 이 실습은 v3 PDF나 다른 연도의 ZIP을 읽지 않는다. [팀 서버 집계](project-server.md#후보-탐색용-행정동-생활인구-집계)에서 만든 `workspace/coffee-indicator-screening/population.csv`도 필요하다. 분석 환경과 경계 점검용 패키지, 한글 차트 글꼴을 준비한 뒤 저장소 루트에서 실행한다.

```sh
python -m jupyterlab analysis/notebooks/coffee_location_scope.ipynb
python -m nbconvert --to notebook --execute --output-dir workspace/coffee-location-scope analysis/notebooks/coffee_location_scope.ipynb
```

새 커널에서 전체 실행하고, `quarter`를 `'20251'`, `area`를 `'3110003'`으로 바꿔 다시 실행한다. `workspace/coffee-location-scope/`의 후보 CSV에는 원본 값과 지표별 제외 사유가 기록된다. 관측 범위·분포·참고 지도·생활인구 그림과 검산 결과를 [비교 명세](../planning/coffee-location-scope.md)와 대조한다.

## 상권콕 2단계 매출과 폐업률 검증

[1단계의 2025년 ZIP·v4 PDF·참고 도형](#상권콕-1단계-후보지-비교-실습)과 같은 분석 환경을 사용한다. 이 실습은 생활인구 CSV를 읽지 않는다. 인허가 필드·좌표 점검을 함께 재현하려면 [보관 표본 명세](../../evals/coffee-permit-sample-v1.json)의 해시와 일치하는 JSON 두 파일을 로컬 자료 보관본에서 가져와 명세의 경로에 둔다. 공식 샘플 주소는 공개키 `sample`을 사용하며, 내려받는 시점에 따라 응답이 달라질 수 있다. 고정 표본을 준비하지 않아도 같은 분기 분석과 달력 점검을 실행할 수 있다.

```sh
python -m jupyterlab analysis/notebooks/coffee_sales_closure_validation.ipynb
python -m nbconvert --to notebook --execute --output-dir workspace/coffee-sales-closure-validation analysis/notebooks/coffee_sales_closure_validation.ipynb
```

새 커널에서 전체 실행한다. 기본은 4분기·서울 전체·최소 점포 1개다. `quarter = '20251'`, `district = '종로구'`, `minimum_stores = 10`으로 바꿔 재실행한다. 1분기 종로구 38곳에서 공동 표본 9곳, 매출 초과군 4곳 중 폐업률 중앙값 초과 3곳이 나오는지 대조한다. 그림과 후보·구획·민감도·후속 기간 CSV는 `workspace/coffee-sales-closure-validation/`에 저장된다. [수치와 그림 해설](../analysis/coffee-sales-closure-validation.md)

## 상권콕 12개월 영업 지속 자료 점검

같은 분석 환경에 [2023~2025년 분기 ZIP](#다년-커피음료-인과-검증-자료-점검), [공식 상권 목록 v3·v4](#커피음료-상권-경계와-기간-대조)와 [고정 인허가 응답 2개](#상권콕-2단계-매출과-폐업률-검증)를 준비한다. [2022년 입력 명세](../../evals/coffee-survival-v1.json)의 카탈로그에서 해당 연도의 매출·점포 ZIP을 받아 `data/raw/seoul-quarter-files/` 아래에 명세의 상대 경로대로 둔다. 원본이 다시 배포돼 해시가 다르면 로컬 보관본을 사용하거나 새 입력 버전으로 대조한다.

```sh
python -m jupyterlab analysis/notebooks/coffee_survival_readiness.ipynb
python -m nbconvert --to notebook --execute --output-dir workspace/coffee-survival-readiness analysis/notebooks/coffee_survival_readiness.ipynb
```

새 커널에서 전체 실행한 뒤 `first_quarter = "20241"`, `decision = "2025-02-01"`, `followup_end = "2025-12-31"`로 바꾸고 재실행한다. 기본 조건의 골목상권 전 기간 공동 관측 599곳과 달력상 도달 107일이 변경 조건에서 각각 651곳과 293일로 바뀌는지 확인한다. 마지막 절에서 발달상권·전통시장·관광특구의 공동 관측 범위도 대조한다. 분기별 관측·제외 사유 CSV, 원본 버전 대조표, 인허가 날짜 표, 상권 유형별 관측 범위와 그림 세 개는 `workspace/coffee-survival-readiness/` 아래 조건별 폴더에 저장된다. [수치와 그림 해설](../analysis/coffee-survival-readiness.md)

## 꾸준한 수요 첫 검증 자료 준비

[입력 명세](../../evals/seoul-demand-validation-v1.json)의 서울시 카탈로그에서 2024년과 2025년 행정동 매출, 2024년 행정동 점포, 행정동 참고 경계 ZIP을 내려받는다. 공개 파일의 이름을 명세 `file`의 경로에 맞춰 `data/raw/` 아래에 둔다. 실시간 도시데이터 응답은 명세의 해시와 일치하는 로컬 보관본을 사용한다. 같은 분석 환경과 [경계 점검용 패키지](#커피음료-상권-경계와-기간-대조), 한글 차트 글꼴을 준비한다.

```sh
python -m jupyterlab analysis/notebooks/steady_demand_readiness.ipynb
python -m nbconvert --to notebook --execute --output-dir workspace/steady-demand-readiness analysis/notebooks/steady_demand_readiness.ipynb
```

새 커널에서 기본 조건을 실행하고 `quarters = ("20242",)`로 바꿔 재실행한다. 공통 후보가 404개 동에서 394개 동으로 바뀌는지 확인한다. 평가 ZIP은 해시, 내부 날짜와 헤더만 점검한다. 관측 범위·제외 사유·파일 날짜 표와 그림은 `workspace/steady-demand-readiness/` 아래 조건별 폴더에 저장한다. [점검 결과와 예행 조건](../analysis/steady-demand-readiness.md)

## 꾸준한 수요 지표 예행 검증

[첫 검증 자료 준비](#꾸준한-수요-첫-검증-자료-준비)의 분기·경계 ZIP과 분석 환경을 사용한다. 이 노트북에는 실시간 인구 표본이 필요하지 않다.

```sh
python -m jupyterlab analysis/notebooks/steady_demand_pilot.ipynb
python -m nbconvert --to notebook --execute --output-dir workspace/steady-demand-pilot analysis/notebooks/steady_demand_pilot.ipynb
```

새 커널에서 기본 조건을 실행한 뒤 `keep_count = 100`, `focus_rule = "closure_pct"`로 바꿔 전체 실행한다. 기본 조건에서 거래 기준선 50곳과 높은 개업률을 더한 48곳이 기준을 충족하는지 확인한다. 변경 조건에서는 기준선 100곳과 낮은 폐업률을 더한 91곳을 대조한다. 선정 순위, 평가 중앙값과 전체 판정·비교표, 그림 세 개는 `workspace/steady-demand-pilot/` 아래 조건별 폴더에 저장한다. [결과 및 그림 해설](../analysis/steady-demand-pilot.md)

## 꾸준한 수요 거래 중간권 탐색

[지표 예행 검증](#꾸준한-수요-지표-예행-검증)과 같은 고정 ZIP 및 분석 환경을 사용한다.

```sh
python -m jupyterlab analysis/notebooks/steady_demand_middle_band.ipynb
python -m nbconvert --to notebook --execute --output-dir workspace/steady-demand-middle-band analysis/notebooks/steady_demand_middle_band.ipynb
```

새 커널에서 기본 조건을 실행하고 `trim_fraction = 0.375`, `keep_count = 25`로 바꿔 전체 재실행한다. 비교 범위가 202곳에서 102곳으로 바뀌고, 거래 건수 기준선에서 각각 49/50곳과 23/25곳이 기준을 충족하는지 확인한다. 선정 순위, 동별 판정, 거래 구간별 비교표와 그림 두 개는 `workspace/steady-demand-middle-band/` 아래 조건별 폴더에 저장한다. [분석 결과와 그림 해설](../analysis/steady-demand-middle-band.md)

## 신규 가게의 개업 전후 자료 연결 점검

분석용 Python 환경에서 실행한다. [인허가 공개 응답 명세](../../evals/coffee-permit-sample-v1.json)의 두 파일과 [행정동·실시간 자료 명세](../../evals/seoul-demand-validation-v1.json)의 `sales`, `stores`, `areas`, `realtime_sample`을 `data/raw/` 아래 표시된 경로에 준비한다. SHA-256으로 저장본을 대조한다. 점포별 거래 후보는 [점검 보고서](../analysis/new-store-data-readiness.md)의 공식 자료 목록에서 확인할 수 있다.

```text
python -m nbconvert --to notebook --execute --output-dir workspace/new-store-data-readiness analysis/notebooks/new_store_data_readiness.ipynb
```

기본값은 2024년 1~3분기다. `NEW_STORE_AUDIT_QUARTERS=20242,20243`을 환경 변수로 지정하면 2~3분기로 바꿔 다시 실행한다. 그림은 `workspace/new-store-data-readiness/<분기들을 하이픈으로 연결>/data-coverage.png`에 생성된다.

## 서울 커피숍 조기 폐업 분석

기본 입력은 팀 PostgreSQL의 `early_closure_v1`이다. 분석 환경에서 Tailscale에 연결하고 OpenSSH로 [팀 서버 SSH 접속](project-server.md#팀-서버-db-조회)이 되는지 먼저 확인한다. 노트북은 등록된 서버 호스트 키를 사용하고 서버 쪽에서 기존 `dashboard` 계정으로 조회한다. 로컬에는 저장소의 [입력 명세](../../evals/early-closure-v1.json)가 필요하다. DB의 원본 해시 목록·파일별 행 수·관측 종료일을 확인하며 접속 오류나 버전 불일치는 노트북에 표시한다.

저장소 루트에서 분석용 Python 환경을 활성화하고 [노트북](../../analysis/notebooks/coffee_early_closure.ipynb)을 새 커널로 전체 실행한다. 일괄 실행은 다음과 같다.

```text
python -m nbconvert --to notebook --execute --output-dir workspace/coffee-early-closure analysis/notebooks/coffee_early_closure.ipynb
```

기본값은 12개월이다. `COFFEE_CLOSURE_MONTHS`를 `6`으로 지정한 후 같은 명령을 실행하면 6개월 결과를 확인한다. 그림 네 장과 집계 CSV는 각각 `workspace/coffee-early-closure/12m/`과 `workspace/coffee-early-closure/6m/`에 생성된다. `closure-group-distributions.png`는 폐업 기록 유무별 지표 분포를 보여주고, `closure-group-summary.csv`는 지표별 중앙값과 표본 수를 담는다.

### 로컬 원본으로 재현

[입력 명세](../../evals/early-closure-v1.json)의 8개 파일을 내려받아 `data/raw/` 아래에 준비한다. 원본의 SHA-256을 확인해 읽는다. 자치구 경계 파일을 읽으려면 `pyshp`가 필요하다. [설치 버전](#상권-경계-준비)

분석 환경에서 `COFFEE_CLOSURE_INPUT`을 `files`로 설정한 뒤 같은 노트북을 실행한다. macOS·Linux는 실행 명령 앞에 `COFFEE_CLOSURE_INPUT=files`를 붙이고, PowerShell은 `$env:COFFEE_CLOSURE_INPUT = 'files'`로 설정한다. DB 실행으로 돌아갈 때는 변수를 해제하거나 `db`로 설정한다. 같은 관찰 기간의 출력 경로는 두 입력 방식이 사용하므로 결과를 대조할 때는 먼저 실행한 결과를 따로 보관한다.

## 행정동 두 흐름 탐색

저장소 루트에서 분석용 Python 환경을 활성화한다. 환경을 새로 만들 때 기존 venv 준비 절차나 아래 uv 예시를 사용한다. `nbconvert`와 `ipykernel`은 일괄 실행에, `pytest`는 합성 표본 검사에 사용한다.

```powershell
uv venv --python 3.13.5 .venv
uv pip install --python .venv -r requirements.txt nbconvert ipykernel pytest
. .\.venv\Scripts\Activate.ps1
```

Tailscale에 연결해 [팀 서버 SSH](project-server.md#팀-서버-db-조회)를 확인한다. 아래 추출은 서버의 읽기 계정으로 SQL 파일을 stdin에 전달한다. 기존 CSV로 같은 버전을 재현할 때는 추출을 건너뛴다. 노트북에서 표마다 기간·조회 행 수·CSV 해시를 확인한다. 한글 그림은 맑은 고딕, AppleGothic, Noto Sans CJK KR 또는 나눔고딕을 사용한다.

```powershell
python analysis/src/dong_flow.py export
python -m pytest analysis/tests/test_dong_flow.py
python -m nbconvert --execute --to notebook --output default.ipynb --output-dir workspace/dong-flow-exploration analysis/notebooks/dong_flow_exploration.ipynb
$env:DONG_FLOW_SCENARIO = 'masked'
python -m nbconvert --execute --to notebook --output masked.ipynb --output-dir workspace/dong-flow-exploration analysis/notebooks/dong_flow_exploration.ipynb
Remove-Item Env:DONG_FLOW_SCENARIO
```

[노트북](../../analysis/notebooks/dong_flow_exploration.ipynb) 파라미터 셀에서 업종·동·성별·복수 연령층·복수 요일·시간을 변경할 수 있다. 기본 실행은 청운효자동 여성 20·30대의 토·일 14~17시를 계산하며, `masked`는 같은 업종·요일·시간에서 창신2동 여성 0~9세를 계산한다. 기본 그림은 `workspace/dong-flow-exploration/figures/`, 변경 조건 그림은 그 안의 `masked/`에 저장된다. 실행본과 입력 CSV도 같은 Git 제외 작업 폴더에 보관한다. [후보별 근거와 수치](../analysis/dong-flow-exploration.md)

## 행정동 비교 검증 화면

일별 생활인구 갱신은 합성 API 응답과 모의 시계로 API 응답 처리 및 시작·정기 실행을 검사한다. PostgreSQL 적재 검사는 스키마와 역할을 만들 수 있는 격리된 테스트 DB의 DSN을 `DONG_POPULATION_TEST_DSN`으로 전달한다. 운영 실행은 [서버 운영](project-server.md#행정동-생활인구-일별-갱신)을 따른다.

```powershell
python -m unittest discover -s tests/integration -p test_dong_population_refresh.py -v
```

분기 자동 갱신의 DB 검사는 같은 조건의 격리 DSN을 `DONG_INDUSTRY_REFRESH_TEST_DSN`으로 전달한다. 신규 분기 공개와 기존 분기 보존을 함께 대조한다.

```powershell
python -m unittest discover -s tests/integration -p test_dong_industry_refresh.py -v
```

프로젝트 분석 환경에 [경계 점검용 패키지](#상권-경계-준비)를 설치한다. [입력 명세](../../evals/seoul-demand-validation-v1.json)의 `areas` ZIP을 명세 경로에 둔 후 저장소 루트에서 실행한다.

```sh
python scripts/prepare_dong_boundaries.py data/processed/dong-boundaries.geojson
node --input-type=module --check < frontend/src/dongs.js
node --test frontend/tests/*.test.mjs
cd backend
sh gradlew bootJar
```

검증용 대시보드는 [팀 DB 확인](project-server.md#행정동-비교-검증-환경)에 적힌 읽기 전용 테이블이 있는 PostgreSQL과 [대시보드 프로필](#d8d9-api와-대시보드)이 필요하다. 실행 후 `/dongs.html`을 연다. 참고 경계 파일은 Git에서 제외되며, 파일이 없으면 행정동 목록에서 수치를 확인할 수 있다.

자동 검사는 기존 PostgreSQL 백엔드 테스트에 `DONG_TEST_DB=1`을 추가해 실행한다. CI와 같이 테스트용으로 분리한 빈 데이터베이스에 연결한다. 테스트는 트랜잭션 안에서 `dong_raw`와 `dong_stats`의 합성 자료를 만들고 롤백한다.

PC에서 휠이나 확대·축소 버튼으로 확대 수준을 조절하고 지도를 드래그해 이동한다. ‘전체’ 버튼으로 서울 전체 보기로 돌아온다. 지도에 키보드 포커스가 있으면 방향키로 이동하고 `+`, `-`로 확대·축소한다. 필터·상세 패널은 제목줄을 드래그하거나 이동 손잡이에 포커스를 둔 뒤 방향키로 옮긴다. 제목줄의 버튼으로 각 패널을 접고 펼친다.

복수 연령·토요일 14~17시를 적용하고 두 동을 차례로 가리킨다. 각 동에 0.25초 머물렀을 때 커서 옆에 해당 동의 수치가 나타나고, 동을 벗어나거나 지도를 드래그하면 사라지는지 확인한다. 청운효자동을 클릭한 뒤 사직동을 가리켜 상세 패널과 미리보기에 두 동이 동시에 표시되는지 확인한다. 상세 패널을 접은 상태에서도 미리보기를 확인한다. [커서 미리보기 검증](../implementation/2026-11-21-dong-hover-preview.md) 업종만 바꿔 지도 범례·채색은 같고 상세 지표만 바뀌는지 비교한다. 참고 경계에 없는 동은 선택 목록에서 조회한다. 업종 상세의 분기 값, 백분위, 최근 8분기, 실제 0과 결측은 [업종 상세 검증 사례](../implementation/2026-11-21-dong-industry-detail.md)와 대조한다. [시각화 검증 기록](../implementation/2026-11-21-fullscreen-dong-map.md) · [팀 DB 원천 대조](../implementation/2026-11-21-dong-dashboard.md)
