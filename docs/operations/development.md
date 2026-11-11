# 개발 환경 안내

## 현재 상태

실행 가능한 백엔드·프런트엔드·DB 구성과 제품 테스트 명령은 아직 없습니다. `infra/`는 구성 안내 단계이며 `scripts/`에는 저장소 검사·Git 협업 스크립트가 있습니다. Docker 사용 여부와 Java·Node 버전은 최초 구현 때 확정합니다.

## 분석용 Python (Windows PowerShell)

Python 기준 버전은 루트 `.python-version`의 **3.13.5**입니다. 사용자가 선택한 방식으로 가상환경을 생성·활성화한 뒤 저장소 루트에서 실행합니다.

```powershell
python --version
python -m pip install -r requirements.txt
python -m jupyter lab
```

첫 명령으로 활성 환경 버전이 기준과 일치하는지 확인합니다. 직접 의존성은 `requirements.txt`에 기록되어 있으며 하위 의존성까지 고정한 잠금 파일은 아닙니다. 이 안내는 설치·실행 검증 완료 기록이 아닙니다.

노트북은 `analysis/notebooks/`, 재사용 코드는 `analysis/src/`, 계산 검증은 `analysis/tests/`에 둡니다. 입력은 로컬 `data/`, 결과는 로컬 `workspace/`에 저장합니다. 노트북 커밋 전 출력에 원본 데이터·개인정보·비밀정보·생성물이 남지 않도록 정리합니다.

## 변경 확인

### 서울시 공개 API 샘플 수집

저장소 루트에서 Python으로 실행합니다. 인증키 설정 없이 공개 `sample` 키만 사용합니다.

```powershell
python scripts/collect_public_samples.py
python -m unittest discover -s tests/integration -p test_public_samples.py -v
```

매번 `data/raw/seoul-public-samples/` 아래 새로운 실행 폴더에 성공한 원본 JSON과 `run.json` 실행 시각·소스·건수·성공/실패를 기록합니다. 원본과 생성물은 Git에서 제외합니다. 하나라도 실패하면 종료 코드 1을 반환하며, 성공한 다른 원본과 실패 이유는 보존합니다. 결과 코드·표본 행·인구 장소 확인은 전체 데이터 품질 검사가 아닙니다.

샘플 응답은 요청한 장소를 확인하는 데 사용할 수 없고, 조회 범위는 원천의 공개 샘플 제한을 따릅니다. 원천이 안내한 HTTP를 사용하므로 이 명령에 실제 인증키를 넣을 수 없게 했습니다. 운영 인증키로 대상 상권·기간을 수집하는 기능은 아직 없습니다. [조사 기록](../implementation/2026-11-11-d1-source-investigation.md)을 확인합니다.

```powershell
git diff --check
git status --short
```

관련 기능을 구현할 때 실제 빌드·테스트·실행·종료 명령과 확인한 버전을 이 문서 또는 별도 운영 문서에 추가합니다. 합성 데이터 기반 검사와 실제 API 검사를 구분하고 호출량 및 인증 조건을 기록합니다.

## 협업 환경

저장소 검사·GitHub CLI 준비·CI·브랜치 운영은 [팀 Git 운영](team-github.md), 개인 도구 연결은 [스킬·플러그인 기준](../agent-guidelines/skills-and-plugins.md)을 따릅니다.

CI의 Linux 실행 환경은 `ubuntu-24.04`로 고정합니다. 초기 실행에서 `ubuntu-latest`가 Ubuntu 26.04를 선택해 기준 Python 3.13.5를 찾지 못했으므로, Python 기준 버전을 유지하며 실행 환경을 명시했습니다.
