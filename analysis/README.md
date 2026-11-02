# Analysis

탐색적 분석과 가설 검증 코드 및 결과를 관리합니다. 원본 데이터, 실행 환경, 분석 단위와 제외 기준을 기록하고 재현 가능하도록 구성합니다.

## Python 환경 (Windows PowerShell)

Python 3.13.5를 기준으로 사용자가 원하는 방식으로 가상환경을 생성한 뒤, 저장소 루트에서 의존성을 설치합니다.

```powershell
python -m pip install -r requirements.txt
python -m jupyter lab
```

위 명령은 사용할 가상환경을 활성화한 상태에서 실행합니다. `.venv`는 Git에 포함하지 않습니다. 직접 지정한 패키지 버전은 `requirements.txt`에 기록되며 하위 의존성까지 고정한 잠금 파일은 아닙니다. Spring 백엔드는 별도의 Java 환경을 사용합니다.
