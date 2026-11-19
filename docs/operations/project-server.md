# 프로젝트 서버 운영

팀원은 Tailscale에서 지정 기기의 18090 포트로 대시보드에 접속한다. PostgreSQL 17은 프로젝트 전용 Docker 네트워크에서 동작한다. 이전 독립 DB 컨테이너와 접속 터널은 철회했고 기존 볼륨과 초기 백업은 보관했다.

## 시작과 확인

서버의 배포 경로는 `~/.local/share/trading-area-project`다. 다음 명령은 그 안의 `infra/server`에서 실행한다.

```sh
docker compose up -d --wait db dashboard
docker compose ps
docker compose logs --tail 50 dashboard
docker compose run --rm --no-deps analysis
```

대시보드와 DB는 재시작 정책이 적용된다. 분석은 실행할 때마다 보관한 원본에서 표와 차트를 만든다. 수집은 서버에 SSH로 로그인한 뒤 아래 명령으로 시작한다. 서울시 키를 숨김 입력하면 광화문·덕수궁 인구를 15분 간격으로 받아 저장한다. 이 원천 호출은 HTTP를 사용하며 키는 프로세스 메모리에만 둔다. 터미널에서 Ctrl+C로 중지한다.

```sh
docker compose run --rm collector
```

## 설치와 복구

새 설치 시 저장소 구조를 유지하고 Java 21로 backend에서 `sh gradlew bootJar`를 실행하거나 같은 버전의 빌드 결과를 복사한다. 원본은 data/raw, 준비한 경계는 data/processed에 둔다. infra/server/.env에 DB_ADMIN_PASSWORD, READER_PASSWORD, COLLECTOR_PASSWORD를 서로 다른 임의 값으로 지정하고 DASHBOARD_BIND_IP에 팀 네트워크 주소를 넣는다. .env는 소유자만 읽도록 한다. 초기화 SQL은 컨테이너의 postgres 사용자가 읽을 수 있어야 한다. `docker compose build collector analysis`로 작업 이미지를 준비한다.

서버 배포 경로에서 backups 디렉터리를 준비한 뒤 infra/server에서 아래와 같이 백업한다. 복원 시험은 빈 별도 DB를 만들어 진행한다. pg_dump는 DB 자료를 보관하므로 원본 파일과 서버 접속 설정은 별도로 보관한다.

```sh
umask 077
docker compose exec -T db pg_dump -Fc -U postgres trading > "../../backups/trading-$(date -u +%Y%m%dT%H%M%SZ).dump"
```
