# D11 분석 실행과 재현

## 입력과 환경

Python 기준은 `.python-version`의 3.13.5이며 기존 가상환경 방식을 유지한다. 저장소 루트에서 `requirements.txt`의 pandas·Matplotlib·JupyterLab 등을 설치한 환경을 사용한다. DB 서버·서울시 API 키는 필요하지 않다. 데이터와 결과는 각각 `data/`, `workspace/`에 보존한다.

입력은 [D7 명세](../../evals/d7-quarter-input-v1.json)의 2025년 매출·점포 ZIP 두 개다. ZIP을 풀지 않고 `data/raw/seoul-quarter-files/d7-2025-v1/` 아래 `sales.zip`, `stores.zip`으로 둔다. 원본 확보와 이용 조건은 [개발 환경](development.md#d7-분기-비교-입력-적재와-대조)을 따른다. 해시가 다르면 원본 보관본을 확보하거나 새 입력 버전을 별도 검증하며 이번 명세를 검사 통과 목적으로 바꾸지 않는다.

차트에는 시스템 한국어 글꼴 AppleGothic(macOS), Malgun Gothic(Windows), NanumGothic 또는 Noto Sans CJK KR 중 하나가 필요하다. 없으면 글꼴 설치 후 Matplotlib 글꼴 캐시를 갱신하고 다시 실행한다. 사용한 글꼴은 `run.json`에 기록된다. 다른 글꼴·OS의 이미지 바이트가 같다고 보장하지 않는다.

## 명령 실행

macOS의 프로젝트 `.venv` 예시다. Windows는 `.venv/bin/python`을 `.venv\Scripts\python.exe`로 바꾼다.

```bash
.venv/bin/python -m unittest discover -s analysis/tests -v
MPLCONFIGDIR="$PWD/workspace/d11/matplotlib" .venv/bin/python -m analysis.src.d11_comparison
```

두 번째 명령은 원본 해시·키·선택 지표·건수를 검증하고 16행을 8개 상권·분기 관측으로 대응한다. 계산 오류·필수값 결측·범위 불일치가 있으면 중단하며 0으로 숨기지 않는다. 다른 출력 폴더는 `--output-dir workspace/d11-repeat`로 지정한다. `MPLCONFIGDIR`는 Bash의 선택적 로컬 글꼴 캐시 설정이며 Windows 명령의 필수 부분이 아니다.

| 로컬 산출물 | 내용 |
| --- | --- |
| `workspace/d11/tables.json` | 원천 검사·입력 버전, 분기 값과 절대/상대 변화, 후보 차이, 프랜차이즈 비중·%p 변화, 표본 수·중앙값·범위 |
| `workspace/d11/quarterly-trends.png`, `stores-composition.png` | 단위·출처를 표시한 분기 추이와 점포 구성 차트 |
| `workspace/d11/run.json` | 실행 시각, 입력과 별개인 코드 해시, Git 기준 커밋, Python·pandas·Matplotlib·글꼴, 출력 해시, 난수 미사용 |

입력 메타데이터의 다운로드 시각은 동결된 버전의 수집 시각이다. 현재 실행 시각은 `run.json.executed_utc`로 구분한다. 이번 분석은 원본·DB·인구 이력을 변경하지 않는다.

## 노트북

```bash
.venv/bin/python -m jupyter lab analysis/notebooks/d11_comparison.ipynb
```

노트북에서 커널이 프로젝트 Python 3.13.5인지 확인하고 처음부터 모든 셀을 실행한다. 검증된 입력을 로딩한 뒤 후보 차이, 분기 변화, 기술통계, 점포 구성과 차트를 순서대로 보여 준다. 다시 실행하면 숫자·범위가 재현되어야 한다. 노트북 결과도 `workspace/d11/`에 생성된다.

기존 `start_eda.ipynb`는 D4 과거 보관 원본을 사용하는 별도 시작 노트북이다. D11은 D7 연간 ZIP을 읽으며 과거 D4 원본을 복원한 것으로 기록하지 않는다. 노트북을 커밋할 때 코드 셀의 `execution_count`는 null, `outputs`는 빈 목록으로 정리하고 실행한 사본은 `workspace/`에 둔다. 생성 차트·JSON·실행 노트북은 Git 제외 대상이다.

## 완료 확인

1. 분석 검사에서 0 분모의 증감률·비중은 결측과 이유를 유지하고 실제 0은 보존하는지 확인한다.
2. 새 커널에서 전체 노트북을 실행한다. 같은 입력을 CLI로 재실행해 `tables.json` 해시를 대조한다. 같은 실행 환경의 차트도 해시와 눈으로 확인한다.
3. [분석 요약](../analysis/2025-coffee-comparison.md)의 4분기 예외, 매출·거래 증감 방향, 점포 수·비중을 계산 결과와 대조한다. 범위·제외·한계를 함께 읽는다.
4. 저장소·협업 검사와 `git diff --check`를 수행한다. 분석 계산 검사는 CI의 기존 analysis/tests에서 실행되며 실제 원본 로딩·차트 렌더링은 보관 입력이 있는 로컬에서 별도로 검증한다.
