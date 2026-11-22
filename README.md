# 상권 분석 웹 대시보드

예비 창업자가 서울의 후보 상권을 비교할 수 있도록 **분기별 업종 통계와 시간대별 행정동 생활인구**를 제공하는 데이터 분석 프로젝트입니다.

**상권콕은 처음 창업을 준비하는 사람이 한 지도에서 핵심 지표를 비교해 입지 후보를 빠르게 좁히도록 돕습니다.** 소상공인365의 상세 분석을 보완하는 초기 탐색 도구입니다. [기획 배경](docs/planning/analysis-story.md#기획-배경)

공공 API의 호출 제한과 장애 상황에서도 데이터를 안정적으로 수집·저장·조회하는 파이프라인을 설계하고 검증합니다. [프로젝트 철학과 두 가지 목표](docs/planning/analysis-story.md#프로젝트-철학과-두-가지-목표)

**지정 팀 서버에서 두 상권의 2025년 커피·음료 업종을 비교할 수 있습니다.** 서버 DB의 2025년 매출·점포와 행정동별 생활인구를 분석해 다음 화면의 지표와 표시 방식을 정리했습니다. [현재 상태와 남은 작업](docs/planning/roadmap.md) · [분석 결과와 화면 지표](docs/analysis/2025-server-results.md) · [서버 운영](docs/operations/project-server.md)

**졸업작품 시연 화면**은 팀 서버에서 열 수 있습니다. [상권콕 시연 화면](http://100.120.80.79:18090/dongs.html) · [시연 배포와 복구](docs/operations/project-server.md#졸업작품-시연-배포)

행정동 비교 화면은 공통 8주의 요일·영업시간·고객층별 내국인 생활인구를 서울시 참고 경계에 표시합니다. PC 지도는 화면 전체에서 확대·이동할 수 있고 필터와 상세 패널을 접거나 옮길 수 있습니다. 상세 패널에는 분기 업종 지표와 최근 8분기 추세를 표시합니다. [검증 화면 실행](docs/operations/development.md#행정동-비교-검증-화면) · [공식 경계와 팀 인계 상태](docs/planning/system-roadmap.md#현재-구현-상태)

## 프로젝트 구조

```text
Trading_Area_Analysis/
├── .github/              # PR 템플릿·CI·보호 정책
├── backend/src/           # Spring Boot 데이터 적재·조회 API
├── frontend/src/          # 상권 비교·참고 경계·인구 현황
├── analysis/
│   ├── notebooks/        # 탐색적 분석 노트북
│   ├── src/              # 재사용 가능한 분석 코드
│   └── tests/            # 분석 계산 검증
├── configs/              # 비밀값 없는 공통 설정
├── infra/                # 로컬 DB와 팀 서버 배포 설정
├── docs/
│   ├── planning/         # 분석 스토리·핵심 기준·로드맵·열린 과제
│   ├── architecture/     # 시스템 구성과 설계
│   ├── api/              # 원천 데이터·서비스 API 명세
│   ├── operations/       # 환경 준비·실행·운영 안내
│   ├── implementation/   # 구현 및 검증 기록
│   └── agent-guidelines/ # 공통 개발·검증 원칙
├── scripts/              # 수집·검사·운영 보조 스크립트
├── tests/
│   ├── integration/      # 외부 API·DB·서비스 연동 검증
│   └── e2e/              # 수집부터 화면까지 흐름 검증
├── evals/                # 데이터 품질·공간 결합·분석 평가 기준
├── data/
│   ├── raw/              # 로컬 원본 데이터 (Git 제외)
│   └── processed/        # 로컬 정제 데이터 (Git 제외)
├── workspace/            # 실행 결과·차트·보고서 (Git 제외)
├── AGENTS.md             # 프로젝트 개발 지침
├── .python-version       # 분석용 Python 기준 버전
└── requirements.txt      # 분석용 직접 의존성
```

| 영역 | 책임과 안내 |
| --- | --- |
| [backend](backend/AGENTS.md) | 수집, 정제·저장, 조회 API |
| [frontend](frontend/AGENTS.md) | 지도·상권 비교, 기준 시점과 데이터 상태 표시 |
| [analysis](analysis/AGENTS.md) | 탐색적 분석, 가설 검증, 재현 가능한 분석 코드 |
| [configs](configs/AGENTS.md) / [infra](infra/AGENTS.md) | 공통 설정과 실행 인프라 분리 |
| [scripts](scripts/AGENTS.md) / [tests](tests/AGENTS.md) / [evals](evals/AGENTS.md) | 실행 보조, 기능 검증, 데이터·분석 품질 평가 |
| [data](data/AGENTS.md) / [workspace](workspace/AGENTS.md) | 로컬 데이터와 생성물 분리 |
| [docs](docs/AGENTS.md) | 기획·명세·설계·운영·구현 기록 |

## 개발 시작

작업 지침은 [AGENTS.md](AGENTS.md), 필수 기준은 [핵심 기준](docs/planning/core-decisions.md)을 확인합니다. 다음 작업은 [분석 로드맵](docs/planning/analysis-roadmap.md)과 [시스템 구현 로드맵](docs/planning/system-roadmap.md)에서 확인합니다. [두 작업이 만나는 지점](docs/planning/roadmap.md#두-작업이-만나는-지점) · [확인 과제](docs/planning/open-issues.md)

분석용 Python과 백엔드·DB 준비 및 검증 명령은 [개발 환경 안내](docs/operations/development.md)에 있습니다. 로컬 대시보드는 Spring Boot에서 HTML·CSS·JavaScript를 제공합니다. 대시보드·수집기·분석·PostgreSQL은 팀 서버에 배포했습니다. 계획서 기술의 채택 여부는 [시스템 구현 로드맵의 검토 항목](docs/planning/system-roadmap.md#계획서-기술의-채택-검토)을 따릅니다. [프로젝트 서버 운영](docs/operations/project-server.md)

## 데이터와 해석

분기 통계는 과거 기간의 지표이고 현재 인구는 개별 관측 시점의 현황입니다. 통계 상권과 실시간 장소도 서로 다른 공간 단위이므로 매핑 검증 전에는 결합하지 않습니다. 출처·기준 기간·관측 시각·단위·결측·한계는 결과와 함께 기록합니다.

`dev-agent-local-llm`의 역할별 폴더와 문서 구성을 참고했습니다. 해당 프로젝트의 제품 요구사항과 장비·모델 조건은 승계하지 않습니다. Git 협업은 아래의 프로젝트별 활성화 조건을 따릅니다.

## 팀 협업과 에이전트

[공통 에이전트 지침](docs/agent-guidelines/AGENTS.md)에 구현·검증 스킬 사본과 팀원별 적용 방법을 보관합니다. [스킬·플러그인 기준](docs/agent-guidelines/skills-and-plugins.md)은 작업별 사용 조건과 연결 확인 방법을 안내합니다.

[팀 Git 운영](docs/operations/team-github.md)에 작업 브랜치·PR·필수 CI·자동 병합·정리 절차가 있습니다. 비공개 GitHub 저장소에 main 보호·필수 CI·squash 자동 병합·병합 후 브랜치 삭제 설정을 적용했습니다. 초기 CI 및 병합 결과는 [초기 설정 PR](https://github.com/KWH9788/Trading_Area_Analysis/pull/1)에서 확인할 수 있습니다. 수집기와 백엔드 기능 검사는 CI에서 실행합니다.

README는 이 파일 하나로 유지합니다. 하위 영역의 역할·구현 상태·작업 규칙은 위 표의 `AGENTS.md`에 정리하고, 상세 명세와 운영 절차는 `docs/`에서 관리합니다.

Write 협업자는 보호 API 대신 `main-protection` CI 결과를 조회합니다. GitHub App 연결·개인키 등록 후 실제 보호 CI 성공을 확인했습니다. 설정 방법은 [팀 Git 운영](docs/operations/team-github.md)을 따릅니다.
