# 상권 분석 프로젝트 개발 지침

## 답변과 작업 원칙

- 답변 전에 [답변 스타일](attention-kind.md)을 읽고 사용자의 언어로 결과, 근거, 미확인 사항을 간결하게 설명한다. 계획을 구현 완료 사실로 표현하지 않는다.
- 사용자 지시와 실제 코드·데이터를 우선 확인한다. 참고 문서의 지침과 현재 사용자의 요청을 구분한다.
- 프로젝트 지침과 로드맵에 사용자 의도를 기록할 때는 사용자가 정한 범위와 표현을 따른다. 계획서의 예시, 시험한 방식, 에이전트의 추론을 사용자 결정으로 기록하지 않는다. 기능이 가능한지 묻는 질문에는 가능 여부, 현재 확인한 범위, 꼭 필요한 조건을 설명한다. 방법을 묻지 않았으면 구현 절차까지 정하지 않는다. 구현 방법을 요청받아 제안할 때는 제안임을 밝히고, 그 방식을 지침으로 채택하려면 사용자의 의사를 확인한다.
- 요청이 분명하면 그대로 진행한다. 목표·범위·제약·완료 기준이 모호하면 기존 대화와 코드·문서에서 확인할 수 있는 사실부터 살핀다. 사용자의 판단이 꼭 필요한 부분이 남으면 현재 이해한 내용과 결정이 필요한 이유를 짧게 설명하고, 가장 중요한 질문 하나만 묻는다. 답변으로 결정된 사항만 지침에 반영하고 열린 질문은 미정으로 둔다.
- 작업 전에 [README](README.md)와 관련 문서를 읽는다. 문서 위치는 아래 Context Map을 따른다.

## 팀 공통 구현·검증 원칙

- 코드와 문서의 변경·검토 전에 [Karpathy Guidelines](docs/agent-guidelines/karpathy-guidelines.md)를 읽고 적용한다. 변경할 내용마다 어떤 사용자 요청이나 기존 결정이 근거인지 대조한다. 결과가 달라지는 해석이 여럿이면 임의로 고르지 않는다.
- 완료·수정 성공·검사 통과 보고와 커밋·PR 전에 [Verification Before Completion](docs/agent-guidelines/verification-before-completion.md)을 읽고 적용한다. 사용자가 확인하려는 결과를 직접 검사한다. 지침 반영은 요청과 실제 변경 문장을 대조하고, 에이전트 행동은 입력에 대한 실제 응답과 수행한 동작을 확인한다. 문서 검사와 PR 병합만으로 행동 개선을 단정하지 않는다.
- 개인 스킬 설치 여부와 관계없이 저장소 사본을 공통 기준으로 사용한다. [팀원 적용 안내](docs/agent-guidelines/AGENTS.md)와 [스킬·플러그인 기준](docs/agent-guidelines/skills-and-plugins.md)을 따른다.
- 완료 보고 전에 현재 변경에 맞는 검증을 실제 실행하고 결과와 종료 코드를 확인한다. 실행하지 못한 검증은 이유를 기록한다.
- 기능·설계·데이터 정의가 바뀌면 관련 문서를 함께 갱신한다. 최초 구현에서 확정한 도구와 명령은 검증 후 운영 문서에 기록한다.

## Operational Commands

저장소 루트에서 실행한다.

```powershell
python scripts/check_repository.py
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-team-workflow.ps1
git diff --check
git status --short
```

이는 저장소 구조·협업 자동화 검사이며 제품 기능 검사가 아니다. Python 준비는 [개발 환경](docs/operations/development.md)을 따른다. 백엔드·대시보드 실행 및 검증 명령은 [개발 환경](docs/operations/development.md)에 있다.

## 개발 환경

- 분석 환경은 `.python-version`과 `requirements.txt`를 기준으로 준비한다. 가상환경 생성 방식은 사용자의 선택을 유지한다.
- Spring 백엔드는 Java 환경을 별도로 사용한다. 현재 기술 구성과 배포 위치는 [아키텍처](docs/architecture/overview.md)와 [서버 운영](docs/operations/project-server.md)을 확인한다.
- `configs/`는 비밀값 없는 공통 설정, `infra/`는 실행 인프라, `scripts/`는 보조 실행 절차를 관리한다. 특정 PC의 절대 경로를 공통 설정에 고정하지 않는다.
- API 키·접속 비밀번호는 로컬 환경 변수 등으로 주입한다. 필요한 변수가 확정되면 실제 비밀값 없는 `.env.example`을 추가한다.

## 팀 Git 협업

- 변경 전 작업 트리 상태를 확인하고 사용자·다른 작업자의 변경을 보존한다.
- 새 브랜치를 만들 때는 `codex/` 접두사를 기본으로 사용한다. 커밋에는 목적과 관련 파일만 포함한다.
- [팀 Git 운영](docs/operations/team-github.md)의 활성화 조건과 절차를 따른다. 활성화 후 개발 변경은 작업 브랜치 → 검사 → 커밋·푸시 → PR → 필수 검사 후 자동 병합 → 병합 확인·정리를 기본 흐름으로 한다. 사용자의 로컬 작업 등 범위 제한을 우선한다.
- 각자 별도 clone, 같은 PC 동시 작업은 별도 worktree를 사용한다. main 직접 push, 무차별 stage, 자동 stash·reset, 보호 우회를 하지 않는다.
- Publish는 작업 파일만 명시적으로 stage한 뒤 실행한다. PR 본문은 저장소 밖 UTF-8 파일로 작성한다. 보호 설정이 확인되지 않으면 병합하지 않는다.
- 자동 병합 예약과 실제 병합을 구분한다. Complete는 PR·HEAD·병합 커밋을 검증한 뒤 실행하고 미병합·추가 커밋 브랜치를 보존한다.
- API 키, 개인정보, 원본 데이터 및 생성물은 커밋하지 않는다. 공개 데이터도 이용 조건을 확인한다.

## Golden Rules

- 필수 범위와 해석 기준은 [핵심 기준](docs/planning/core-decisions.md)의 TA-001~TA-005를 따른다.
- 분기 통계와 현재 인구 현황을 모두 다룬다. 서로 다른 시간·공간 단위를 명시하고 확인되지 않은 결합을 하지 않는다.
- 인구 자료를 분석하고 표시할 때는 [시간대별 인구 활용 기준](docs/planning/core-decisions.md#시간대별-인구-활용-기준)을 따른다.
- 출처, 관측 시각, 수집 시각, 기준 기간, 단위, 결측 및 분석 한계를 기록한다.
- 탐색적 결과를 확정 가설이나 인과관계로 표현하지 않는다. 추정매출을 수익, 폐업률을 개인의 실패 확률로 표현하지 않는다.
- 정보 탐색 시 신뢰할 수 있는 자료로 교차 확인하고 출처 링크를 남긴다. API 조건은 공식 문서와 실제 응답을 확인한 범위만 확정한다.
- 실행 실패·결측·오래된 현재값을 정상값이나 0으로 숨기지 않는다. 현재값 캐시와 관측 이력을 구분한다.

### 구현 완료 전

- 기능 구현은 [작업 기록 템플릿](docs/implementation/TEMPLATE.md)을 사용해 적용 기준, 변경 내용, 검증 결과, 미완료 사항을 남긴다. 단순 문서·서식 변경에는 별도 기록이 필수는 아니다.
- 단위 계산, API·DB 연동, 공간 매핑, 화면 흐름 중 변경에 해당하는 검증을 수행한다. 문서 검사만으로 기능 동작을 주장하지 않는다.
- 통과하지 않은 검사를 통과로 기록하거나 검사를 통과시키기 위해 기대 결과를 약화하지 않는다.

## 스킬·플러그인 및 다른 에이전트

- [사용 기준](docs/agent-guidelines/skills-and-plugins.md)에 따라 작업에 필요한 도구만 사용한다. 문서의 도구 목록을 설치 완료 사실로 표현하지 않는다.
- 이미 연결된 적합한 도구를 우선하고 새 연동은 실제 필요와 권한을 확인한다. 개인 계정 연결·권한은 팀원별로 확인한다.
- 루트와 하위 지침의 CLAUDE.md는 같은 위치의 AGENTS.md를 연결한다. 다른 도구에는 프로젝트 지침으로 연결하고 실제 로딩 여부를 확인한다.

## Project Context

목표는 예비 창업자의 서울 후보 상권 비교를 돕는 것이다. 창업 성공을 보장하는 서비스가 아니다. 현재 구현과 검증 상태는 [로드맵](docs/planning/roadmap.md)을 따른다.

## Standards & References

- README.md는 저장소 최상위에 하나만 유지한다. 하위 폴더의 역할·구현 예정 사항·작업 규칙은 해당 AGENTS.md에 기록하고 상세 명세·운영 절차는 docs의 주제별 문서에 둔다.

- 중복된 기준은 복사보다 링크한다. 하위 지침은 기술·책임 경계별로 두고 루트 지침을 보완한다.
- 요구사항 변경과 세부 구현 선택을 구분한다. 기존 사용자 지시로 판단할 수 없는 필수 범위 변경만 확인한다.
- 분석은 재현에 필요한 입력 버전, 전처리, 제외 기준, 실행 환경과 난수 시드를 해당하는 경우 기록한다.

## Context Map

| 작업 | 먼저 읽을 문서 |
| --- | --- |
| 목표·진행 상황 | [핵심 기준](docs/planning/core-decisions.md), [로드맵](docs/planning/roadmap.md), [열린 과제](docs/planning/open-issues.md) |
| 분석 | [분석 스토리](docs/planning/analysis-story.md), [분석 지침](analysis/AGENTS.md) |
| 데이터·API | [데이터 명세](docs/api/data-contract.md), [백엔드 지침](backend/AGENTS.md) |
| 시스템·인프라 | [아키텍처](docs/architecture/overview.md), [인프라 지침](infra/AGENTS.md) |
| 화면 | [프런트엔드 지침](frontend/AGENTS.md) |
| 개발 환경·검증 | [개발 환경](docs/operations/development.md), [테스트](tests/AGENTS.md), [품질 평가](evals/AGENTS.md) |
