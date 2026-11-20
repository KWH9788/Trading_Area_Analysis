# 2025년 상권 분석에 사용할 서버 자료

서울 전체의 매출·점포와 행정동별 생활인구는 [팀 서버 DB 조회 절차](../operations/project-server.md#팀-서버-db-조회)에 따라 PostgreSQL 데이터베이스 `trading`에서 조회한다.

| 테이블 · 뷰 | 한 행의 의미 | 제공하는 값 |
| --- | --- | --- |
| `seoul_2025.sales` | 분기·상권·업종별 추정매출 | 원본 55개 열. 매출 금액과 거래 건수, 요일·시간대 등 |
| `seoul_2025.stores` | 분기·상권·업종별 점포 통계 | 원본 14개 열. 점포 수와 개업·폐업 수 등 |
| `seoul_2025.living_population_domestic` | 날짜·시간·행정동별 내국인 추정 인구 | 원본 32개 열. 공통 4개 열과 성·연령별 28개 열 |
| `seoul_2025.living_population_foreign` | 날짜·시간·행정동·체류 유형별 외국인 추정 인구 | 원본 6개 열. 공통 4개 열과 중국인·그 외 외국인 2개 열 |
| `seoul_2025.living_population` | 두 테이블의 공통 지표를 조회하는 뷰 | `kind`, `day`, `hour`, `dong`, `population`, `missing_reason` |
| `seoul_2025.living_file` | 인구 유형별 월간 원본 파일 | 출처, 파일명, 확인 시각, SHA-256, 행 수 |

적재기는 `living_file.kind`의 `domestic`을 내국인 테이블로 보내고, `long_stay`와 `short_stay`를 외국인 테이블로 보낸다. 두 테이블의 `kind`는 원본 파일에서 가져온 이 유형을 그대로 표시한다. CSV 공통 열은 `기준일ID`, `시간대구분`(한국 시각), `행정동코드`, `총생활인구수`다. 이름이 있는 원본 열은 모두 텍스트로 보존한다. 두 테이블에는 공통 집계용 날짜·시간·행정동 코드·수치 인구 열도 있다.

매출·점포 자료는 2025년 1~4분기를 포함한다. 상권·업종 코드와 이름을 원본 그대로 보존했다. 사용한 파일의 출처와 확인값은 테이블 설명과 [분기 자료 명세](../../evals/d7-quarter-input-v1.json)에 있다. [서울시 추정매출](https://data.seoul.go.kr/dataList/OA-15572/F/1/datasetView.do) · [서울시 점포 통계](https://data.seoul.go.kr/dataList/OA-15577/F/1/datasetView.do)

## 생활인구 조회와 원본 확인

평일 낮 12시 내국인 평균과 유효 관측일 수는 공통 조회 뷰에서 구할 수 있다. 성·연령별 값은 내국인 테이블에서, 체류 유형과 국적별 값은 외국인 테이블에서 조회한다.

```sql
SELECT dong, round(avg(population), 1) AS average_people,
       count(population) AS observed_days
FROM seoul_2025.living_population
WHERE kind = 'domestic' AND hour = 12 AND extract(isodow FROM day) <= 5
GROUP BY dong
ORDER BY dong;
```

서버의 `data/raw/living-dong-2025`에는 월별 ZIP과 내려받기 기록이 있다. `living_file`에서 유형과 월을 지정해 검증에 사용한 원본을 찾는다. 다음 쿼리는 2025년 1월 내국인 자료의 기록을 조회한다. [서울시 생활인구 원본 목록](https://data.seoul.go.kr/dataVisual/seoul/seoulLivingArchive.do)

```sql
SELECT filename, sha256, row_count
FROM seoul_2025.living_file
WHERE kind = 'domestic' AND month = '202501';
```

`psql`을 종료하고 [서버 배포 루트](../operations/project-server.md#시작과-확인)에서 ZIP 내부의 CSV를 확인한다.

```sh
python3 -m zipfile -l data/raw/living-dong-2025/LOCAL_PEOPLE_DONG_202501.zip
```

헤더는 34개 파일에서 UTF-8(BOM 허용), 2개 파일에서 CP949로 읽혔다. CSV 각 행 끝의 이름 없는 빈 필드는 적재에서 제외했다. 적재 절차는 [서버 운영](../operations/project-server.md#2025년-생활인구-원본-적재)에 있다.

## 자료 검증과 누락

매출 85,732행과 점포 304,775행은 DB에서 다시 읽어 모든 행·열을 원본과 대조했다. 생활인구는 36개 ZIP의 SHA-256과 파일별 행 수를 `living_file`과 대조했다. 기본키 `(kind, day, hour, dong)`로 유형·날짜·시각·행정동별 중복을 막는다. [생활인구 적재 검증](../implementation/2026-11-20-living-population-csv.md)

생활인구 11,079,281행은 내국인 3,693,812행, 장기체류 외국인 3,693,512행, 단기체류 외국인 3,691,957행이다. 세 유형 모두 424개 행정동과 363개 날짜에서 관측됐다. 7월 8일과 9일은 세 유형 모두 원본에 없고, 나머지 날에도 행정동이나 시간대가 일부 빠진다. 기록된 행의 총인구 열에는 빈값이나 비공개 기호가 없었다.

행정동과 통계 상권은 경계가 다르다. 둘 사이의 공간 관계를 확인하기 전에는 생활인구를 개별 상권의 방문자 수로 표시하지 않는다.
