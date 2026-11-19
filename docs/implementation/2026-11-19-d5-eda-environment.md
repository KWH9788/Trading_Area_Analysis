# D5 팀원용 EDA 환경

## 목적과 적용 기준

TA-002·TA-003·TA-005에 따라 팀원이 D4에서 대조한 두 입력을 독립적으로 읽고 출처·시점·검증 범위를 확인할 수 있게 한다.

## 변경 내용

[로더](../../analysis/src/d5_inputs.py)는 보관된 파일을 읽어 [D4 입력 명세](../../evals/d4-input-v1.json)의 해시와 대조한다. 분기·상권·업종과 인구 장소·관측 기간을 각각 선택할 수 있다. 보관 파일을 직접 읽으므로 API 키나 DB 연결이 필요 없다. [시작 노트북](../../analysis/notebooks/start_eda.ipynb)과 [실행 안내](../operations/development.md#분석용-python-windows-powershell)를 추가했다.

## 데이터와 분석 조건

`d4-input-v1`은 커피·음료 업종의 2025년 1·2분기 매출·점포 8행과 POI009의 인구 관측 4행이다. 분기 자료와 인구 자료의 공간 관계는 미확인이다. 시간, 단위, 결측 및 추정치 해석은 [데이터 사전](../api/data-contract.md#d4-분석-입력-데이터-사전과-판정-기준)과 [D4 검사 기록](2026-11-19-d4-input-validation.md)을 따른다.

## 검증 결과

Windows에서 Python 3.13.5로 별도 가상환경을 만들고 아래 명령을 해당 환경의 Python으로 실행했다. 모두 종료 코드 0이다.

```powershell
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s analysis/tests -v
python -m unittest discover -s tests/integration -p 'test_quarter_raw_eval.py' -v
python -m nbconvert --to notebook --execute --ExecutePreprocessor.timeout=45 --output-dir workspace --output d5-start-eda-verified analysis/notebooks/start_eda.ipynb
```

로더 테스트 2개와 기존 분기 평가 테스트 4개가 통과했다. 새 커널에서 노트북 전체를 실행해 버전과 실제 행 수(분기 8행, 인구 4행)를 확인했다. 인구 관측 시각·수집 실행 ID·추정 범위도 D4 결과와 일치했다. 실행 출력은 로컬 `workspace/d5-start-eda-verified.ipynb`에 보관한다.

## 미완료와 한계

실데이터 실행은 동일 PC의 새 가상환경에서 확인했다. GitHub의 `product-tests`에도 합성 입력 로더 검사를 추가했다. 팀원의 별도 PC에서 실데이터를 확인하려면 이용 조건에 맞게 D4 보관 파일을 확보한 뒤 실행 안내를 따른다. 이 표본의 정합성은 전체 분기 통계에 대한 검증을 대신할 수 없다.
