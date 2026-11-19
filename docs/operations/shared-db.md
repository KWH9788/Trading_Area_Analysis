# 팀 공유 PostgreSQL

팀의 Tailscale 기기에서 PostgreSQL 17과 프로젝트 테이블 6개를 운영한다. 각 팀원은 기기에 대한 Tailscale 접근 권한, SSH 로그인 권한, 용도에 맞는 DB 계정이 필요하다. 접속 주소·계정 정보는 팀 내부에서 전달한다.

## 팀원 PC에서 접속

아래 명령의 SSH_TARGET을 팀에서 받은 사용자명@기기주소로 바꿔 실행한다. 터미널을 열어 두면 이 PC의 55439 포트를 통해 서버의 DB에 접속할 수 있다.

```sh
ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:55439:/home/data/.local/share/trading-area-shared-db/socket/.s.PGSQL.5432 SSH_TARGET
```

DB 접속 도구에서 호스트는 `127.0.0.1`, 포트는 `55439`, 데이터베이스는 `trading_shared`로 설정한다. 대시보드·분석에는 조회 계정 `trading_reader`, 수집에는 `trading_collector`를 쓴다. 접속 시험은 `SELECT current_database(), current_user;`로 한다. 데이터를 삭제하거나 다시 만드는 자동 테스트는 별도의 시험 DB에서 실행한다.

## 서버 운영과 확인 범위

서버의 `~/.local/share/trading-area-shared-db`에서 `docker compose ps`로 상태를 확인한다. PostgreSQL은 로컬 소켓으로만 연결을 받고, 이름 있는 Docker 볼륨에 데이터를 보관한다. Docker 부팅 시 자동 시작이 활성화되어 있고 DB 재시작 정책은 `unless-stopped`다.

같은 디렉터리에서 다음 명령으로 백업할 수 있다. `admin-exec`는 서버 관리용이다.

```sh
umask 077
./admin-exec pg_dump -Fc -U postgres trading_shared > "backups/trading_shared-$(date -u +%Y%m%dT%H%M%SZ).dump"
```

2026-11-19에 초기 백업을 별도 시험 DB로 복원해 테이블 6개를 확인했다. DB 컨테이너를 재시작한 뒤 Mac에서 두 계정으로 조회하고, 수집 계정에서 시험 행을 쓴 뒤 취소했다. 서버 전체 재부팅, 다른 팀원 PC의 접속, 운영 데이터 이전 및 이전 후 백업 복원 검증은 남아 있다. 초기 백업은 같은 서버에 있다.
