# 2025년 상권 분석에 사용할 서버 자료

[팀 서버 DB 조회 절차](../operations/project-server.md#팀-서버-db-조회)에 따라 PostgreSQL 데이터베이스 `trading`에 접속한다. 대시보드의 두 후보 상권 자료는 기존 테이블에 있고, 아래 테이블은 서울 전체를 탐색할 때 사용한다.

| 테이블 | 한 행의 의미 | 보관한 값 |
| --- | --- | --- |
| `seoul_2025.sales` | 분기·상권·업종별 추정매출 | 원본 55개 열. 매출 금액과 거래 건수, 요일·시간대 등 |
| `seoul_2025.stores` | 분기·상권·업종별 점포 통계 | 원본 14개 열. 점포 수와 개업·폐업 수 등 |
| `seoul_2025.living_population` | 한 날짜·한 시각·한 행정동·한 인구 유형 | 날짜(day), 서울 시각(hour), 행정동 코드(dong), 유형(kind), 추정 인원(population), 값이 없는 이유(missing_reason) |
| `seoul_2025.living_file` | 인구 유형별 월간 원본 파일 | 출처, 파일명, 확인 시각, SHA-256, 행 수 |

생활인구 유형은 내국인(domestic), 장기체류 외국인(long_stay), 단기체류 외국인(short_stay)이다. 서울시가 제공한 성·연령 또는 국적별 세부 열은 유형별 원본 파일에 보관했다. 서버의 `data/raw/living-dong-2025`에 월별 파일과 내려받기 기록이 있다. [서울시 생활인구 원본 목록](https://data.seoul.go.kr/dataVisual/seoul/seoulLivingArchive.do)

매출·점포 자료는 2025년 1~4분기를 포함한다. 상권·업종 코드와 이름을 원본 그대로 보존했다. 사용한 파일의 출처와 확인값은 테이블 설명과 [분기 자료 명세](../../evals/d7-quarter-input-v1.json)에 있다. [서울시 추정매출](https://data.seoul.go.kr/dataList/OA-15572/F/1/datasetView.do) · [서울시 점포 통계](https://data.seoul.go.kr/dataList/OA-15577/F/1/datasetView.do)

## 적재 결과

매출 85,732행과 점포 304,775행은 DB에서 다시 읽어 모든 행·열을 원본과 대조했다. 생활인구는 36개 파일의 행 수와 DB 건수가 각각 일치했다. 같은 인구 유형·날짜·시각·행정동의 중복은 없었다.

생활인구 11,079,281행은 내국인 3,693,812행, 장기체류 외국인 3,693,512행, 단기체류 외국인 3,691,957행이다. 세 유형 모두 424개 행정동과 363개 날짜에서 관측됐다. 7월 8일과 9일은 세 유형 모두 원본에 없고, 나머지 날에도 행정동이나 시간대가 일부 빠진다. 기록된 행의 총인구 열에는 빈값이나 비공개 기호가 없었다.

## 조회 예시

다음 쿼리는 관측이 있는 행정동별로 평일 낮 12시의 내국인 생활인구를 평균낸다. 누락된 날을 0명으로 넣지 않으며, 평균에 실제로 들어간 날 수도 함께 보여준다.

```sql
SELECT dong, round(avg(population), 1) AS average_people,
       count(population) AS observed_days
FROM seoul_2025.living_population
WHERE kind = 'domestic' AND hour = 12 AND extract(isodow FROM day) <= 5
GROUP BY dong
ORDER BY dong;
```

행정동과 통계 상권은 경계가 다르다. 둘 사이의 공간 관계를 확인하기 전에는 생활인구를 개별 상권의 방문자 수로 표시하지 않는다.
