# 팀 Git 협업 운영

## 적용 범위와 현재 상태

원격 저장소는 `origin`의 `KWH9788/Trading_Area_Analysis`이며 현재 로컬 기본 브랜치는 `main`입니다. 2026-11-02 인증된 KWH9788 계정에 비공개 저장소를 생성했습니다. 원격 기본 브랜치 main과 보호 설정·자동 병합 설정을 API로 확인했습니다. 초기 CI와 병합 결과는 [PR #1](https://github.com/KWH9788/Trading_Area_Analysis/pull/1)에 기록합니다. 스크립트는 `main`을 기준으로 하므로 다른 기본 브랜치를 사용하는 경우 먼저 정책과 스크립트를 함께 수정합니다.

한 작업은 한 `codex/<작업명>` 브랜치와 한 PR로 관리합니다. 각자 별도 clone을 사용하고 같은 PC의 동시 작업은 별도 worktree로 분리합니다. 타인의 변경을 자동 stash·reset·폐기하지 않습니다.

협업 운영이 활성화된 뒤의 개발 변경 요청은 브랜치 생성 → 검사 → 작업 파일 커밋·푸시 → PR → 필수 검사 통과 후 자동 병합 → 병합 확인 후 정리를 기본 흐름으로 합니다. 사용자가 로컬 작업 등으로 범위를 제한하면 우선합니다. 최초 main은 기존 로컬 초기 커밋으로 생성했고, 이후 프로젝트 구성 변경은 PR #1을 통해 검증·병합합니다.

## 환경과 최초 활성화

Git, Python 3.10 이상(프로젝트 분석 기준은 3.13.5), Windows PowerShell 5.1 또는 PowerShell 7, 본인 계정으로 인증한 `gh`가 필요합니다. `gh auth login`은 팀원별로 진행하며 토큰을 저장소에 넣지 않습니다.

macOS에서는 `brew install gh powershell`로 도구를 준비하고 `gh auth login --hostname github.com --web --git-protocol https`로 본인 계정을 연결합니다. 아래 명령의 `powershell`은 macOS·Linux에서 `pwsh`로 바꿉니다. Publish 내부 검사는 실행 중인 PowerShell 호스트를 재사용하므로 Windows 전용 실행 파일명에 의존하지 않습니다. `python --version`, `pwsh --version`, `gh auth status`, `gh repo view --json nameWithOwner,viewerPermission`으로 실행 환경과 대상 저장소 접근을 확인합니다.

1. 기존 변경을 보존한 작업 브랜치에서 이 구성과 검사 결과를 검토합니다. 도입 전부터 main에 있던 미커밋 변경은 버리거나 자동 커밋하지 않습니다.
2. 워크플로 파일을 GitHub에 반영하고 PR에서 검사 이름과 실제 성공 결과를 확인합니다.
3. 관리자는 현재 보호 설정을 조회해 [.github/main-protection.json](../../.github/main-protection.json)과 비교합니다. 기존의 더 강한 규칙·추가 필수 검사를 제거하지 않습니다. 파일은 원하는 최소 정책이며 자동 적용되지 않습니다.
4. main에 PR 경유, 관리자 보호, 최신 main 반영, 필수 검사 4개, 강제 푸시·삭제 금지를 설정합니다. 사람 리뷰 0명은 기본 제안이며 기존 더 강한 리뷰 조건은 유지합니다.
5. squash 병합과 자동 병합을 활성화합니다. 원격 작업 브랜치 자동 삭제는 선택 사항이며 Complete도 병합 증거 확인 후 처리합니다.
6. 아래 보호 조회가 성공하고 실제 PR의 CI 결과가 확인된 뒤 협업 운영 활성화를 기록합니다. 실제 결과는 PR의 필수 검사와 MERGED 상태를 확인합니다.

```powershell
gh repo view --json nameWithOwner,defaultBranchRef,viewerPermission
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check-main-protection.ps1 -Repository KWH9788/Trading_Area_Analysis
```

협업자의 Publish는 branch protection API를 조회하지 않습니다. Administration: read 권한만 가진 GitHub App이 CI에서 보호 설정을 검사하고, 협업자는 자신의 Write 계정으로 현재 HEAD의 main-protection 검사 결과만 읽습니다. App 인증이 없거나 보호 설정·결과 조회가 실패하면 자동 병합을 차단합니다. ruleset만 사용하는 환경은 별도 검증 코드가 필요합니다.

## 작업 시작

```powershell
git status --short
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/team-workflow.ps1 -Action Start -Name feature-name
```

Start는 깨끗한 작업 트리에서 최신 origin/main을 가져와 새 브랜치를 생성합니다. 기존 브랜치 이름이나 미커밋 변경이 있으면 보존하고 중단합니다. 이미 작업 중인 브랜치는 상태와 PR을 확인한 후 재사용합니다.

## 검사·PR·자동 병합

```powershell
python scripts/check_repository.py
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-team-workflow.ps1
git diff --check
git add -- path/to/task-file
git diff --cached
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/team-workflow.ps1 -Action Publish -Title "변경 목적" -BodyFile "$env:TEMP\trading-pr.md"
```

본문 파일은 실행 전에 저장소 밖에 UTF-8로 작성하고 [PR 템플릿](../../.github/pull_request_template.md)을 따릅니다. 적용한 지침, 요청한 결과를 확인한 근거, 관련 문서와 실제 구현을 대조한 결과를 해당하는 경우 본문에 적습니다. Publish는 전달한 본문 파일을 그대로 사용합니다. 경로 예시의 `path/to/task-file`은 실제 작업 파일로 바꿉니다.

Publish는 미선택 변경이 남으면 중단하고, 문서 검사와 협업 스크립트 검사를 실행합니다. 명시적으로 stage한 파일만 커밋한 뒤 push하고 PR을 생성 또는 갱신합니다. 현재 HEAD의 main-protection CI 성공을 확인한 후 현재 HEAD를 지정해 squash 자동 병합을 요청합니다. 보호 CI 결과 조회가 실패하면 이미 만든 PR과 브랜치를 보존하고 병합 요청은 하지 않습니다. 대기는 최대 10분이며 시간 초과 시 PR 검사를 확인한 뒤 Publish를 재실행합니다. 자동 병합 예약은 병합 완료가 아닙니다.

기능 구현 시 관련 기능 테스트를 별도로 실행하고 CI에 추가합니다. 현재 스크립트 검사는 제품 기능 검사를 대신하지 않습니다.

## 필수 CI

- `repository-checks`: 문서 링크, 에이전트 연결, 공통 사본 해시, Git 제외 규칙과 공백 검사.
- `workflow-tests`: 임시 로컬 Git 저장소와 GitHub 모의 응답으로 협업 스크립트 동작 검사.
- `main-protection`: App 토큰으로 관리자 보호·최신 main 요구·필수 검사 4개·PR 요구·강제 push 및 삭제 금지를 확인합니다.
- `product-tests`: 공단 가게 목록 수집·조회 등 수집·분석 테스트와 H2 및 CI용 PostgreSQL을 사용한 백엔드 테스트, PostgreSQL 수집 조정 테스트. 행정동 집계·업종 검사와 분기 업종 통계 적재 SQL의 합성 검사는 CI용 PostgreSQL에서 실행합니다. 행정동 지도 좌표, 확대 제한, 업종 추세의 결측과 0 처리는 Node에서 검사합니다. 실제 공단 API와 보관된 원본의 정합성 검사는 로컬에서 수행합니다.
- `required-checks`: 선행 검사 4개가 모두 성공했을 때만 통과. 실패·취소·건너뜀은 통과가 아닙니다. 서버의 필수 검사 이름은 기존 `required-checks`를 유지합니다.

경로 필터로 필수 검사를 생략하지 않습니다. 기능 테스트를 추가하면 job과 최종 gate의 needs·성공 조건을 갱신합니다. 서버 보호의 필수 검사 이름을 바꾸는 경우 보호 정책과 실제 서버 설정도 함께 갱신합니다. 현재 체크는 비밀정보 전체 탐지기나 전체 제품 동작·데이터 품질 보증이 아닙니다.

## 자체 러너 실행 환경

PR 검사 5개는 저장소 전용 GitHub Actions 러너의 `self-hosted`, `Linux`, `ARM64`, `trading-ci` 레이블에 배정한다. 기존 검사 이름, GitHub App으로 확인하는 보호 정책, PostgreSQL 서비스와 필수 검사 조건을 적용한다. 협업 및 보호 스크립트는 Linux의 PowerShell 7에서 실행한다.

현재 구성은 호스트 파일과 SSH 에이전트를 공유하지 않는 macOS의 전용 Colima Ubuntu 24.04 VM과 VM 내부 Docker를 사용한다. 러너는 GitHub에 저장소 단위로 등록하며, 개인 인증·운영 DB·프로젝트 원본은 VM에 복사하지 않는다. 비공개 저장소의 포크 PR 워크플로 실행 정책은 비활성 상태를 전제로 한다. 같은 저장소에 코드를 푸시하는 계정은 이 러너에서 코드를 실행할 수 있으므로 저장소 쓰기 권한을 관리한다.

VM 내부에 Git, GitHub CLI, PowerShell 7, Docker와 공식 Linux ARM64 GitHub Actions 러너가 필요하다. Python과 Java는 워크플로에서 설치한다. 러너 서비스는 `/opt/trading-ci-runner`에 설치하고 전용 계정으로 실행한다. Docker 서비스 컨테이너는 VM에서만 실행한다. 새 러너를 등록할 때는 저장소의 임시 등록 토큰을 사용하고 종료 후 폐기한다.

```bash
colima start trading-ci --vm-type vz --cpu 4 --memory 6 --disk 18 --mount none --mount-inotify=false --activate=false --ssh-config=false --port-forwarder none
colima status --profile trading-ci
colima ssh --profile trading-ci -- sudo /opt/trading-ci-runner/svc.sh status
gh api repos/KWH9788/Trading_Area_Analysis/actions/runners --jq '.runners[] | {name, status, busy}'
```

호스트가 절전 상태이거나 VM이 꺼져 있으면 다음 검사가 대기할 수 있다. 작업 중에는 VM을 유지하고, 재시작 후 서비스와 GitHub의 `online` 상태를 모두 확인한다. 러너 구성이 바뀌기 전 만든 워크플로 실행을 재시도하면 원래 커밋의 워크플로가 사용된다. 기존 PR은 러너 전환을 병합한 main을 작업 브랜치에 반영해 새 커밋에서 실행한다.

## 병합 확인과 정리

```powershell
gh pr checks <번호> --required
gh pr view <번호> --json state,mergeStateStatus,url
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/team-workflow.ps1 -Action Complete -PullRequest <번호>
```

Complete는 동일 저장소·main 대상·현재 브랜치와 정확히 같은 HEAD의 MERGED PR인지 확인합니다. 병합 커밋이 origin/main에 포함되어야 합니다. 원격 브랜치에 추가 커밋이 있으면 삭제하지 않습니다. 동일 SHA에 대한 lease로 원격 브랜치를 삭제하고 main을 fast-forward한 뒤 로컬 작업 브랜치를 정리합니다. squash 이력을 확인했기 때문에 이때만 로컬 강제 삭제를 사용합니다.

다른 worktree가 main을 사용하거나 로컬 main을 fast-forward할 수 없으면 정리를 중단합니다. 원격 삭제가 먼저 완료됐을 수 있으므로 상태를 확인해 재개합니다. 미병합 브랜치는 삭제하지 않습니다.

## 실패와 복구

main이 앞서면 작업 브랜치에 origin/main을 merge하고 관련 검사를 다시 실행합니다. 불명확한 충돌은 의미를 확인합니다. 강제 push나 `--admin` 병합 우회는 하지 않습니다. 권한·네트워크 문제는 원인과 남은 상태를 보고하고 필요한 설정이 복구된 뒤 재개합니다.

2026-11-02 저장소 생성 전에는 CLI의 보호 API 조회가 404를 반환했습니다. 당시 조회 범위와 생성 후 확인 결과는 [설정 이력](../agent-guidelines/skills-and-plugins.md#2026-11-02-설정-이력)에, 로컬 검사 결과는 [도입 기록](../implementation/2026-11-02-agent-collaboration.md)에 있습니다.

공식 참고: [GitHub 자동 병합 설정](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-auto-merge-for-pull-requests-in-your-repository), [gh pr merge](https://cli.github.com/manual/gh_pr_merge).

## 저장소 생성 확인 (2026-11-02)

사용자가 기존 GitHub 저장소를 아직 생성하지 않았다고 확인했습니다. 인증된 계정에 [KWH9788/Trading_Area_Analysis](https://github.com/KWH9788/Trading_Area_Analysis)를 비공개로 생성했습니다. 이전 404 기록은 생성 전 상태이며 origin을 해당 계정으로 수정했습니다. main 기본 브랜치, 필수 검사 4개와 관리자 보호, 최신 main 요구, 강제 push·삭제 금지, squash 자동 병합과 병합 후 작업 브랜치 삭제 설정을 적용하고 API로 확인했습니다. 이전의 미확인·접근 실패 기록은 생성 전 이력입니다. 실제 CI·병합 결과는 [초기 설정 PR #1](https://github.com/KWH9788/Trading_Area_Analysis/pull/1)에 남깁니다. GitHub 플러그인의 새 저장소 접근은 별도이며 이번 설정에는 인증된 GitHub CLI를 사용했습니다.

## Write 협업자 지원 활성화

1. 기존 보호 검사 App(ID `5523428`)을 이 저장소에 설치하거나 기존 설치의 Selected repositories에 이 저장소를 추가합니다. 권한은 Administration: read와 필수 Metadata: read로 제한합니다.
2. 저장소 Actions 변수 `PROTECTION_APP_ID`에 App ID를, Actions secret `PROTECTION_APP_PRIVATE_KEY`에 App 개인키를 등록합니다. 개인키를 Git·채팅·PR 본문·로그에 넣지 않습니다. 기존 저장소의 secret을 다시 읽어 복사할 수는 없습니다.
3. PR의 main-protection과 최종 required-checks 성공을 확인합니다. 키 설정 전에는 실패가 정상이며 생략·우회하지 않습니다.
4. Write 계정으로 Publish를 실행해 확인합니다. 실제 협업자 계정 검증 전에는 모의 검사와 구분합니다.

토큰은 고정 커밋의 공식 actions/create-github-app-token v2로 현재 저장소에 한정하여 발급하고 작업 종료 시 폐기합니다. App의 권한을 쓰기로 확대하지 않습니다. fork PR에는 secret이 제공되지 않아 검사에 실패할 수 있습니다. 이 팀 절차는 동일 저장소의 작업 브랜치를 사용하며 pull_request_target에서 외부 PR 코드를 실행하지 않습니다.

보호 API 검사는 CI에서만 App 인증으로 수행합니다. 위의 check-main-protection 수동 명령은 관리자 진단용이고 협업자가 실행할 필수 명령이 아닙니다.

2026-11-02 App 접근·secret 등록 후 실제 App CI 성공을 확인했습니다. 최종 gate는 관리자 권한 없는 contents: read·checks: read 토큰으로 현재 HEAD의 보호 검사 결과도 조회합니다. 실제 다른 협업자 계정의 Publish 실행 여부와는 구분합니다.
