# Write 권한 협업자의 PR 자동화 지원

## 목적과 적용 기준

TA-005. Publish에서 Administration: read가 필요한 보호 API를 직접 조회해 Write 협업자가 자동 병합 요청에 도달하지 못하는 문제를 수정합니다.

## 변경

보호 API 조회를 GitHub App 기반 main-protection CI로 이동합니다. Publish는 현재 HEAD, GitHub Actions 앱 ID 15368, 검사 이름과 최신 결과를 검증합니다. App 인증·보호 설정·결과가 누락되거나 실패하면 차단합니다. 정책에 필수 검사 main-protection을 추가하고 최종 gate에 연결합니다.

## 검증

Windows PowerShell 모의 테스트 종료 코드 0: Write 계정의 보호 API 조회를 거부하면서 Publish 성공, API 오류·실패·취소·건너뜀·중립·오래된 결과·다른 SHA·제공자·최신 실패에 대한 거부를 확인했습니다. 기존 브랜치 생성·정리 검사도 통과했습니다. 문서 검사는 통과했습니다.

## 남은 활성화 조건

기존 App의 새 저장소 접근과 PROTECTION_APP_PRIVATE_KEY secret 등록이 필요합니다. 실제 App CI와 Write 협업자 계정 검증은 아직 수행하지 않았습니다. 설정 완료 후 PR 검사를 재실행하고 모든 필수 검사가 성공할 때만 병합합니다.
