# 조기 폐업 분석 입력의 팀 DB 공유

## 목적과 적용 기준

작업용 Mac에 보관한 조기 폐업 분석 입력을 팀원이 PostgreSQL에서 조회할 수 있게 했다. TA-002에 따라 인허가 자료, 행정동별 분기 통계와 참고 자치구 목록을 각각 유지했다. TA-003~TA-005에 따라 원본 식별자·관측 종료일·결측을 기록하고 기존 분석 결과와 대조했다. [핵심 기준](../planning/core-decisions.md)

## 변경 내용

원본 8개를 해시로 확인하고 기존 분석 로더로 정리한 자료를 `trading.early_closure_v1`에 적재했다. 트랜잭션 안에서 파일별 행 수를 대조하고 기존 `dashboard` 계정에 스키마 조회 권한과 테이블 읽기 권한을 부여했다. [적재기](../../scripts/load_early_closure.py) · [접속과 적재 절차](../operations/project-server.md#조기-폐업-분석-자료-조회)

## 데이터와 분석 조건

공유 범위는 2023~2025년 휴게음식점 커피숍 인허가 6,490건, 2022~2023년 행정동·분기별 커피·음료 추정매출 3,359행과 점포 3,396행, 참고 자치구 25곳이다. 인허가에는 기존 중복·위치 처리 결과와 분석 상태를 남겼다. 인허가 번호·업소명·상세 주소와 경계 도형은 공유 범위에서 제외했다. 원본 다운로드와 변경 버전은 파일 목록에서 확인할 수 있다. [입력 버전](../../evals/early-closure-v1.json) · [식품위생업소](https://data.seoul.go.kr/dataList/OA-13663/F/1/datasetView.do) · [추정매출](https://data.seoul.go.kr/dataList/OA-22175/S/1/datasetView.do) · [점포](https://data.seoul.go.kr/dataList/OA-22172/S/1/datasetView.do) · [자치구 영역](https://data.seoul.go.kr/dataList/OA-22161/S/1/datasetView.do)

## 검증 결과

- macOS 분석 환경에서 적재 SQL을 생성했다. PostgreSQL 17 임시 컨테이너에서 행 수 검증을 의도적으로 실패시켜 스키마 전체가 롤백되는지 확인했다. 정상 적재 뒤 같은 SQL은 기존 스키마 오류로 중단됐다.
- 팀 서버에서 적재 트랜잭션이 커밋됐다. 두 DB에서 다섯 테이블의 행 수와 전체 행의 정렬된 JSON 체크섬이 일치했다. 팀 서버의 `dashboard` 계정에 조회 권한이 있고 쓰기 권한이 없는 점을 확인했다.
- 문서의 SQL을 실제 팀 DB에서 실행해 종료 코드 0과 12개월 폐업일 기록 199/1,516건 및 128/1,225건을 확인했다. 6개월 집계도 100/1,516건, 67/1,225건, 52/1,058건으로 기존 결과와 일치했다. [기존 분석 결과](../analysis/coffee-early-closure.md#결과)

## 미완료와 한계

작업용 Mac에서 팀 서버 읽기 계정으로 검증했다. 분석 팀원 기기의 SSH 접근과 첫 조회는 D14에서 확인한다. 후속 노트북 연결과 실행 방법은 개발 환경 문서에 있다. [D14 팀 인계](../planning/system-roadmap.md#병행할-서버-운영과-팀-인계) · [노트북 실행](../operations/development.md#서울-커피숍-조기-폐업-분석)
