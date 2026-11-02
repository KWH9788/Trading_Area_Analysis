# Write 권한 협업자의 PR 자동화 지원

## 목적과 적용 기준

TA-005. Publish에서 Administration: read가 필요한 보호 API를 직접 조회해 Write 협업자가 자동 병합 요청에 도달하지 못하는 문제를 수정합니다.

## 변경

보호 API 조회를 GitHub App 기반 main-protection CI로 이동합니다. Publish는 현재 HEAD, GitHub Actions 앱 ID 15368, 검사 이름과 최신 결과를 검증합니다. App 인증·보호 설정·결과가 누락되거나 실패하면 차단합니다. 정책에 필수 검사 main-protection을 추가하고 최종 gate에 연결합니다.

## 검증

Windows PowerShell 모의 테스트 종료 코드 0: Write 계정의 보호 API 조회를 거부하면서 Publish 성공, API 오류·실패·취소·건너뜀·중립·오래된 결과·다른 SHA·제공자·최신 실패에 대한 거부를 확인했습니다. 기존 브랜치 생성·정리 검사도 통과했습니다. 문서 검사는 통과했습니다.

## 활성화 검증

사용자가 App 접근과 PROTECTION_APP_PRIVATE_KEY를 등록했고, 실행 41418988117의 재검사에서 실제 App 토큰 생성·main 보호 조회와 필수 CI 4개가 모두 성공했습니다. 최종 gate에도 contents: read·checks: read만 가진 기본 CI 토큰으로 현재 HEAD의 보호 검사 결과를 조회하는 검증을 추가했습니다. App 개인키 내용은 조회하거나 기록하지 않았습니다.

실제 다른 협업자의 계정으로 Publish를 실행한 검증은 별도입니다. 권한 모의 테스트와 관리자 권한이 없는 CI 토큰 검증을 그 계정의 실사용 검사로 표현하지 않습니다.
