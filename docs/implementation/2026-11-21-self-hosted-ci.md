# 전용 자체 러너로 PR 검사 실행

## 목적과 적용 기준

GitHub 제공 러너의 지출 한도로 PR 검사가 시작되지 않았다. 필수 검사 결과를 유지하면서 저장소 전용 Linux 러너에서 검사한다. 기존 PR은 [#79](https://github.com/KWH9788/Trading_Area_Analysis/pull/79)에서 추적한다.

## 변경 내용

[PR 검사 워크플로](../../.github/workflows/pr-checks.yml)의 다섯 작업을 전용 ARM64 Linux 러너에 배정했다. Windows PowerShell로 실행하던 두 작업은 PowerShell 7에서 실행한다. PostgreSQL 서비스, 검사 조건과 브랜치 보호 구성은 기존 값을 사용한다. [실행 환경과 관리 절차](../operations/team-github.md#자체-러너-실행-환경)

## 검증 결과

Colima VM 안에서 Docker Linux ARM64, GitHub Actions Runner 2.338.2, PowerShell 7.7.0, GitHub CLI 2.45.0을 확인했다. 공식 릴리스 파일의 SHA-256을 맞췄고 GitHub API에서 저장소 전용 레이블과 러너의 온라인 상태를 확인했다. 포크 PR의 Actions 실행은 비활성 상태다. 저장소 검사와 공백 검사는 로컬에서 통과했다.

## 미완료와 한계

PR에서 다섯 검사와 실제 자동 병합을 확인한다. 호스트와 VM이 실행되는 동안 러너가 작업을 받는다.
