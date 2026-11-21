# 구현 작업 기록 · 행정동 두 흐름 탐색

## 목적과 적용 기준

분석 로드맵 1·2단계의 근거를 재현한다. TA-001에 따라 분기 업종과 시간별 생활인구를 각각 확인했다. TA-002·003의 원천 키, 기간, 단위와 누락 정보를 보존하고 TA-004에 따라 사례의 기술통계와 해석 한계를 기록했다. TA-005를 위해 합성 표본·서버 재조회·새 커널로 대조하고 원본과 생성물을 Git 제외 경로에 두었다. [핵심 기준](../planning/core-decisions.md) · [분석 로드맵](../planning/analysis-roadmap.md)

## 변경 내용

[계산 코드](../../analysis/src/dong_flow.py)와 인접 SQL에 읽기 전용 입력 생성, 분기 지표·관측 범위, 인구 평균·비율·변동·공휴일 비교 및 그림 생성을 추가했다. [노트북](../../analysis/notebooks/dong_flow_exploration.ipynb)은 입력 버전과 조건을 출력한다. [과정 기록](../analysis/dong-flow-exploration.md)에 DF-A1~A4 및 DF-B1~B4 근거를 남겼다. [개발 환경](../operations/development.md#행정동-두-흐름-탐색)과 분석 지침을 연결하고 로드맵에 검토 대기를 표시했다.

## 데이터와 분석 조건

조회 메타데이터의 기준은 2026-11-21 17:57:54 KST다. 2022 Q1~2026 Q2 서울 425개 동의 업종 집계, 2026-09-06~10-31 서울 427개 동의 250m 격자 기반 내국인 생활인구를 사용한다. 참고 경계는 코드 검증에 사용했다. 구현상 선택은 커피·음료, 2025년 거래 상·중·하와 청운효자동, 여성 20·30대 토·일 14~17시다. 변경 조건은 창신2동 여성 0~9세다. 출처 조건, 제외 및 분모 기준, 파일 버전은 과정 기록에 있다. [자료와 산식](../analysis/dong-flow-exploration.md#질문과-입력)

## 검증 결과

Windows PowerShell, Python 3.13.5, pandas 2.2.3, Matplotlib 3.10.3, pytest 9.2.0, nbconvert 7.17.2, 맑은 고딕에서 검증했다. 실행 명령은 [개발 환경](../operations/development.md#행정동-두-흐름-탐색)과 [저장소 공통 검사](../../AGENTS.md#operational-commands)에 있다.

| 검사 | 종료 코드와 근거 |
| --- | --- |
| 읽기 전용 CSV 추출 | 0, 원천 열·행 수와 기간 확인 |
| `python -m pytest analysis/tests/test_dong_flow.py` | 0, 8개 통과. 요일 동등 가중, 종료 제외, 부분·전체 결측, 0인 관측·분모, 교차 열, 거래·개폐업 분모 |
| `python -m unittest discover -s analysis/tests -v` | 0, 기존 검사 포함 19개 통과 |
| `python -m nbconvert --execute` 기본 및 `masked` | 각각 0. 두 조건의 실행본과 PNG가 일치하고 보고서의 기대 수치를 확인했다. 원본 노트북 실행 출력 0개 |
| `python scripts/check_repository.py`, `git diff --check` 및 `git diff --cached --check` | 각 0, 문서 연결 및 변경 공백 검사 |
| `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-team-workflow.ps1` | 0, 격리된 로컬 Git fixture에서 병합 확인·정리까지 검사 |
| `git status --short`, `git check-ignore` | 각 0, 변경 파일 범위와 CSV·실행본·PNG 제외 확인 |

분석 중 합성 표본의 두 번째 토요일 날짜가 월요일로 설정된 것을 발견해 수정했다. 작업 중 저장소 검사에서는 작성 중인 이 작업 기록의 링크가 아직 존재하지 않아 실패했다. 최종 표의 결과는 수정 후 재실행 값이다. 실행 시 PyParsing 사용 중단 안내와 Windows Jupyter 이벤트 루프·커널 연결 경고가 출력됐다. 두 조건의 최종 그림에서 글리프 누락 경고는 없었다.

팀 DB의 독립 SQL로 DF-A2의 추정매출 4,403,365,282원, 거래 350,831건, 전체 점포 124개, 개업 10건, 폐업 7건을 직접 확인했다. DF-B3의 요일 동등 가중 타겟 6,184.993333명과 공휴일 제외 6,283.560764명, DF-B4의 9월 27일 15시와 10월 17일 14시 `*`를 대조했다. 로컬 증거는 `workspace/dong-flow-exploration/`의 `default.ipynb`, `masked.ipynb`, 각 조건의 `*-verification.txt`, `independent-check.csv`에 있다. `figures/`와 `figures/masked/`의 PNG 5장씩은 각 노트북의 표시 출력과 바이트 단위로 일치했다. [그림과 수치 연결](../analysis/dong-flow-exploration.md)

후속 리뷰에서 토요일 평균 7,115.304583명을 소수 둘째 자리인 7,115.30명으로 표시하고 공표율 검산 불일치를 별도 집계했다. 합성 검사 9개와 기본 조건 새 커널 실행은 모두 종료 코드 0이다. 기존 커피 분기 지표와 관측 범위, 대표 동은 이전 버전과 일치했고 개·폐업률 검산 불일치는 18개 분기에서 각각 0건이었다. 기본 노트북 재실행본 `workspace/dong-flow-exploration/review-default.ipynb`의 인구 표와 PNG 5장은 이전 기본 실행본과 일치했다.

## 미완료와 한계

원천 행별 수집 시각, 분기별 적용 경계와 매출·점포의 추정 모집단, 개·폐업률 공식 반올림 절차, 두 인구 원천의 장기 비교 가능성은 미확인이다. 확인한 수치와 그림은 검토 대기 중인 후보 근거다. 표시 항목 결정과 DB 적재는 로드맵의 후속 단계다.
