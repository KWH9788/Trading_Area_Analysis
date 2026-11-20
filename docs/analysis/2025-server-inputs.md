# 2025년 상권 분석에 사용할 서버 자료

서울 전체의 매출·점포는 [팀 서버 DB 조회 절차](../operations/project-server.md#팀-서버-db-조회)에 따라 PostgreSQL 데이터베이스 `trading`에서 조회한다. 행정동별 생활인구는 서버의 원본 ZIP을 분석에 사용한다.

| 테이블 | 한 행의 의미 | 보관한 값 |
| --- | --- | --- |
| `seoul_2025.sales` | 분기·상권·업종별 추정매출 | 원본 55개 열. 매출 금액과 거래 건수, 요일·시간대 등 |
| `seoul_2025.stores` | 분기·상권·업종별 점포 통계 | 원본 14개 열. 점포 수와 개업·폐업 수 등 |
| `seoul_2025.living_file` | 인구 유형별 월간 원본 파일 | 출처, 파일명, 확인 시각, SHA-256, 행 수 |

생활인구 유형은 내국인(domestic), 장기체류 외국인(long_stay), 단기체류 외국인(short_stay)이다. 서울시가 제공한 성·연령 또는 국적별 세부 열은 유형별 원본 파일에 보관했다. 서버의 `data/raw/living-dong-2025`에 월별 파일과 내려받기 기록이 있다. [서울시 생활인구 원본 목록](https://data.seoul.go.kr/dataVisual/seoul/seoulLivingArchive.do)

매출·점포 자료는 2025년 1~4분기를 포함한다. 상권·업종 코드와 이름을 원본 그대로 보존했다. 사용한 파일의 출처와 확인값은 테이블 설명과 [분기 자료 명세](../../evals/d7-quarter-input-v1.json)에 있다. [서울시 추정매출](https://data.seoul.go.kr/dataList/OA-15572/F/1/datasetView.do) · [서울시 점포 통계](https://data.seoul.go.kr/dataList/OA-15577/F/1/datasetView.do)

## 생활인구 원본 파일 읽기

`seoul_2025.living_file`에서 분석에 필요한 유형과 월의 파일명·해시를 확인한다. 다음 쿼리는 2025년 1월 내국인 자료의 기록을 조회한다.

```sql
SELECT filename, sha256, row_count
FROM seoul_2025.living_file
WHERE kind = 'domestic' AND month = '202501';
```

`psql`을 종료하고 [서버 배포 루트](../operations/project-server.md#시작과-확인)에서 ZIP 내부의 CSV를 확인한다.

```sh
python3 -m zipfile -l data/raw/living-dong-2025/LOCAL_PEOPLE_DONG_202501.zip
```

CSV의 `기준일ID`, `시간대구분`(한국 시각), `행정동코드`, `총생활인구수`를 사용한다. 행정동 코드는 문자열로 읽는다. 헤더는 34개 파일에서 UTF-8(BOM 허용), 2개 파일에서 CP949로 읽혔다. 평일 낮 12시의 평균을 구할 때는 해당 시각의 유효 관측만 사용하고, 평균에 들어간 날짜 수를 함께 기록한다.

## 자료 검증과 누락

매출 85,732행과 점포 304,775행은 DB에서 다시 읽어 모든 행·열을 원본과 대조했다. 생활인구는 36개 ZIP의 SHA-256과 파일별 행 수를 `living_file`과 대조했다. 최초 적재 시 같은 인구 유형·날짜·시각·행정동의 중복이 없었다. ZIP 전환 시 평일 낮 12시 내국인의 평균과 유효 관측일 수가 424개 행정동에서 기존 DB 집계와 일치했다. [전환 검증 기록](../implementation/2026-11-20-living-population-zip.md)

생활인구 11,079,281행은 내국인 3,693,812행, 장기체류 외국인 3,693,512행, 단기체류 외국인 3,691,957행이다. 세 유형 모두 424개 행정동과 363개 날짜에서 관측됐다. 7월 8일과 9일은 세 유형 모두 원본에 없고, 나머지 날에도 행정동이나 시간대가 일부 빠진다. 기록된 행의 총인구 열에는 빈값이나 비공개 기호가 없었다.

행정동과 통계 상권은 경계가 다르다. 둘 사이의 공간 관계를 확인하기 전에는 생활인구를 개별 상권의 방문자 수로 표시하지 않는다.
