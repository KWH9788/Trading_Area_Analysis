# macOS Git 협업 실행 환경 보완

## 목적과 적용 기준

사용자 요청에 따라 macOS에서 자동 GitHub 협업을 실행할 수 있도록 도구 누락과 Windows 전용 실행 파일 호출을 해결한다. TA-005의 재현 가능한 검증과 안전한 저장소 관리에 해당한다.

## 변경 내용

- 로컬에 Homebrew로 GitHub CLI와 PowerShell을 설치했다.
- Publish 내부에서 `powershell`을 고정 호출하던 부분을 현재 PowerShell 프로세스 실행 파일 경로로 변경했다. PowerShell 7의 `pwsh`에서도 동일 검사를 실행한다.
- 팀 Git 운영 문서에 macOS 설치·인증·실행 명령을 추가했다.
- 기존 프로젝트 철학 보강 변경은 보존했다. 보호 검사와 HEAD 확인, 병합·정리 조건은 유지한다.

## 데이터와 분석 조건

제품 데이터·API 수집·분석에는 변경이 없다. 인증 정보는 문서나 Git에 기록하지 않는다.

## 검증 결과

- macOS, PowerShell 7.6.9, GitHub CLI 2.103.3, Python 3.13.5에서 확인했다.
- `pwsh -NoProfile -File scripts/test-team-workflow.ps1`: 종료 코드 0, PASS 40개. 임시 Git 저장소와 GitHub 모의 응답으로 Publish·보호 실패 차단·병합 확인 후 정리를 검증했다. 로그는 로컬 임시 폴더의 `trading-workflow-test.log`에 저장했다.

- `python scripts/check_repository.py`: 종료 코드 0, 문서 36개·로컬 링크 103개 및 지침 연결·사본 해시·Git 제외 규칙 확인.
- `git diff --check`: 종료 코드 0.

## 미완료와 한계

GitHub CLI의 본인 계정 인증과 대상 저장소 ADMIN 접근을 확인했다. 실제 PR·CI·병합은 게시 후 별도 확인해야 한다. 로컬 모의 검사 통과는 원격 자동 병합 성공을 의미하지 않는다. Windows 실행은 이 환경에서 재검증하지 않았다.
