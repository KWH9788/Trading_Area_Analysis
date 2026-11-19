# 팀 공통 에이전트 지침

개인 스킬 설치 없이 같은 원칙을 적용하도록 저장소에 지침 사본을 보관합니다. 적용 시점은 [루트 AGENTS.md](../../AGENTS.md)가 정합니다.

| 적용 시점 | 필수 문서 |
| --- | --- |
| 답변 작성 | [답변 스타일](../../attention-kind.md) |
| 코드·문서 변경 및 검토 | [Karpathy Guidelines](karpathy-guidelines.md) |
| 완료·수정 성공·검사 통과 보고, 커밋·PR 전 | [Verification Before Completion](verification-before-completion.md) |
| 팀 환경 준비·외부 도구 사용 | [스킬·플러그인 운영](skills-and-plugins.md) |
| Git 협업 | [팀 Git 운영](../operations/team-github.md) |

## 팀원 적용 방법

1. 각자의 clone에서 기존 변경을 보존하며 최신 기본 브랜치를 반영합니다.
2. Codex는 저장소 루트에서 시작해 AGENTS.md와 작업 영역의 하위 지침을 읽게 합니다. 이 문서의 사본은 자동 검색되는 설치형 스킬이 아니라 AGENTS.md를 통해 읽는 공통 지침입니다.
3. 루트와 backend·frontend·analysis·infra의 `CLAUDE.md`는 같은 위치의 `AGENTS.md`를 연결합니다. 실제 도구에서 읽혔는지 확인합니다.
4. 다른 에이전트는 프로젝트 지침 기능에 루트 AGENTS.md를 연결하거나 세션 시작 시 관련 문서를 읽도록 요청합니다.
5. 개인 스킬·플러그인 설치와 인증은 팀원별로 확인합니다. 저장소를 받았다는 이유로 외부 계정 연결이 완료된 것은 아닙니다.

문서 연결만으로 에이전트 준수가 보장되지는 않습니다. PR의 실제 변경, 실행 증거와 필수 검사를 확인합니다. [현재 CI](../../.github/workflows/pr-checks.yml)는 저장소 문서와 협업 스크립트, main 보호 설정, 수집·분석 테스트, PostgreSQL 연동을 포함한 백엔드 테스트를 검사합니다. 사용자 요청과 실제 변경이 일치하는지, 에이전트가 지침에 따라 행동했는지, 실제 데이터에 대한 분석 결론이 타당한지는 각각 해당 근거로 확인합니다.

## 출처와 갱신

2026-11-02 참고 프로젝트 `dev-agent-local-llm/docs/agent-guidelines/`의 다음 파일을 변경 없이 복사했습니다. 정확한 upstream 커밋은 미확인이며 [사본 해시](sources.json)로 적용 내용을 식별합니다. 해시는 운영체제 차이를 없애기 위해 CRLF를 LF로 정규화한 UTF-8 바이트를 기준으로 합니다. 갱신 시 원문 차이와 라이선스를 검토하고 해시를 함께 갱신합니다.

- [karpathy-guidelines.md](karpathy-guidelines.md): 원문의 MIT 메타데이터 보존. 출처는 [andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills/blob/main/skills/karpathy-guidelines/SKILL.md)이며 링크의 최신 내용을 동기화한 것은 아닙니다.
- [verification-before-completion.md](verification-before-completion.md): [superpowers](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md) 기반 사본. [MIT 라이선스](superpowers-LICENSE.txt)를 함께 보관합니다.
- [Attention-kind](../../attention-kind.md)는 사용자 요청에 따라 2026-11-02 참고 프로젝트 `dev-agent-local-llm/attention-kind.md`의 원문 전체로 교체했습니다. 원문의 메타데이터·문구·서식을 그대로 보존하며 upstream 최신 버전을 조회한 것은 아닙니다.
