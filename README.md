# 숙박업 인허가 레이더 (Lodging Radar)

호스텔업·한옥체험업·외국인관광도시민박업의 **신규 등록 현황**, **관광숙박업 제도 동향**(입법예고·법령해석례·자치법규),
그리고 **전국 삼삼엠투(33m2) 단기임대 매물 분석**을 한 화면에서 보는 정적 웹앱입니다.
빌드 도구 없이 `index.html` + `styles.css` + `app.js` + `rooms33.js` + `data/*.json` 만으로 동작하며,
GitHub Pages에 그대로 올릴 수 있습니다.

- 배포 주소: **https://ajihye-geetori.github.io/Spacejam/**
- 저장소: `ajihye-geetori/Spacejam` (public) — GitHub Pages 는 `gh-pages` 브랜치 루트를 배포합니다.
- 화면: ① 숙박업 신규 등록 현황 ② 주간 비교 ③ 제도 자료실 ④ 단기임대 분석(삼삼엠투)
- 갱신: GitHub Actions 주 1회(월 08:10 KST) 자동 수집 · 커밋 (`.github/workflows/update-data.yml`)

## 데이터 출처 (모두 공개 원문)

| 구분 | 출처 | 수집 스크립트 |
| --- | --- | --- |
| 인허가 등록 | 한국관광공사 **세이프스테이** 「민박업소 인허가 정보 조회」 — 원천: 행정안전부 지방행정인허가데이터 (`data.go.kr` 15044967 관광숙박업 / 15045085 한옥체험업 / 15044966 외국인관광도시민박업) | `scripts/fetch_lodging.py` |
| 입법예고 | **국민참여입법센터** (`opinion.lawmaking.go.kr`) | `scripts/fetch_policy.py` |
| 법령해석례·자치법규·현행 법령 | **국가법령정보센터** (`law.go.kr`) | `scripts/fetch_policy.py` |
| 단기임대 매물 | **삼삼엠투(33m2)** 공개 매물 목록 API (`web.33m2.co.kr/v1/use-auth/rooms`, 비로그인) | `scripts/fetch_33m2.py` |

> 수치는 원본을 그대로 집계하며 임의 보정하지 않습니다. 수집 시각과 기준일은 화면 하단과 `data/summary.json`의 `meta`에 기록됩니다.
> 주소는 2023-01-01 이후 등록 건부터 상세 화면에서 수집합니다(그 이전 건은 지역 정보만 표시).

## 로컬 실행

```bash
cd lodging-radar
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000
```

정적 파일만 읽으므로 별도 설치가 필요 없습니다. (`fetch` 사용으로 `file://` 직접 열기는 동작하지 않습니다.)

## 데이터 수집 · 빌드

표준 라이브러리만 사용합니다(외부 패키지 설치 불필요).

```bash
python3 scripts/fetch_lodging.py        # 등록 목록 + 신규 건 상세(주소) 증분 수집
python3 scripts/fetch_policy.py         # 입법예고 · 법령해석례 · 자치법규 · 현행 법령
python3 scripts/build_data.py           # 웹앱용 집계 파일 생성
python3 scripts/fetch_33m2.py --all     # 삼삼엠투 목록(약 40초) + 상세 증분(기본 2,500건)
python3 scripts/build_33m2.py           # 삼삼엠투 집계 파일 생성
```

- `fetch_lodging.py --full` : 상세(주소)까지 전체 재수집
- `fetch_lodging.py --list-only` : 목록만 갱신
- `fetch_policy.py --only notices|interps|ords|laws` : 단계별 실행 후 `--merge`
- 중단 후 다시 실행하면 상세 캐시(`data/_detail_cache.json`, 저장소에는 올리지 않음)부터 이어서 수집합니다.

### 삼삼엠투(33m2) 수집 주의

- 목록 API는 결과가 **10,000건에서 잘립니다**. `fetch_33m2.py`는 건물유형 12종 × 가격구간으로 슬라이스를 나눠 받고
  `rid`로 중복을 제거합니다(전국 38,245건, 요청 약 400회·40초). 슬라이스가 10,000건에 닿으면 시도 키워드로 한 번 더 쪼갭니다.
- **상세 API는 짧은 시간에 대량 호출하면 IP가 10~15분간 403으로 막힙니다.** 그래서 상세는 신규·변경 매물 우선,
  나머지는 오래된 순으로 하루 2,000~3,000건만 증분 수집합니다(동시 8). 연속 25회 실패하면 스스로 중단합니다.
- 임대인 이름(`hostUser.name`) 등 개인식별정보는 **저장하지 않습니다**. 예약현황(예약률)은 로그인 세션이 필요해 자동 수집에서 제외했습니다.

## 산출 데이터

| 파일 | 내용 |
| --- | --- |
| `data/registrations.json` | 전체 등록 레코드(22,785건, 2026-11-30 수집 기준) + 메타 |
| `data/summary.json` | 연도·월·업종·시군구 집계, 상태 분포 (화면 첫 로딩용) |
| `data/records-<연도>.json` | 연도별 업소 목록 — 선택한 연도만 지연 로딩 |
| `data/weekly.json` | 최근 16주 주간 비교(신규 등록·공식 발표·스냅샷 차이) |
| `data/policy-items.json` | 제도 자료실 항목(요건·사업 영향 포함) |
| `data/policies.json` | 제도 자료 원본(수집 그대로) |
| `data/snapshots/` | 주간 비교용 스냅샷(등록 서명, 제도 자료 목록) |
| `data/rooms33/summary.json` | 삼삼엠투 전국 KPI·시도/시군구·유형·가격/평점 분포·상위 건물 |
| `data/rooms33/rooms-<시도>.json` | 시도별 매물·건물 목록(탭에서 선택할 때 지연 로딩) |
| `data/rooms33/_cache.json` | 상세 캐시(평점·리뷰수·장기할인·보증금·청소비) — 증분 수집용, 저장소에 함께 커밋 |
| `data/rooms33/_prev.json` | 직전 수집의 `rid → 주간사용료` — 신규·제외·가격변동 계산용 |

## 화면 기능

**① 숙박업 신규 등록 현황**
- 서울 / 전국, 연도·월, 자치구, 업종 필터
- 업종별 카드(해당 월 신규 + 연도 누계), 월별 막대 차트(1~12월), 자치구별 월간/연간 집계표
- 업소명·주소 검색, 행을 누르면 주소·인허가번호·영업상태 펼치기

**② 주간 비교**
- 주 단위 이동(최근 16주), 신규 등록 / 기존 자료 수정 / 기간 내 공식 발표 건수
- 이전 주 대비 변경사항 목록(신규 등록·공식 발표·자료 수정). 이전 스냅샷이 없으면 그 사실을 그대로 표시합니다.

**③ 제도 자료실**
- 검색 + 지역·업종·분야·상태·영향·자료 필터
- 두 자료를 선택해 **요건 / 사업 영향**을 나란히 비교(모달), 항목을 누르면 단건 상세

**④ 단기임대 분석(삼삼엠투)**
- KPI: 전국 매물 수·건물 수·2실 이상 건물 비중·1주/4주 중앙값(사분위)·평균 평점
- 지역별 현황: 시도 ↔ 시군구 표 전환, 행을 누르면 그 지역으로 드릴다운
- 가격 분포: 1주 임대료·4주 총액 구간별 막대, 건물유형·방 구성 비중
- 같은 건물 경쟁 분석: 같은 지번·건물에 올라온 호실 수 순위 + 1주 가격 범위·중앙값·평점
- 매물 검색: 시도·시군구·건물유형·1주 가격대·최소 평점 + 매물명/주소 검색, 카드를 누르면 삼삼엠투 원문
- 4주 총액 = (주간 임대료 × (1 − 장기할인율) + 관리비) × 4, 장기할인 정보가 없으면 정가 기준
- 예약현황(예약률)은 로그인 세션이 필요한 정보라 넣지 않았습니다(요청 시 특정 지역·건물만 별도 조회).

## 디자인

딥그린 `#1B4D3E` + 아이보리/화이트 카드. 모바일 우선 반응형(390px~), 태블릿·데스크톱에서 최대 1120px.
히어로 이미지는 생성 이미지(`assets/hero-hanok.jpg`)입니다.

## 배포

1. 저장소 루트에 이 폴더의 파일을 올립니다(경로 유지: `data/`, `scripts/`).
2. Settings → Pages → Source: `Deploy from a branch` → Branch: **`gh-pages`** / `/ (root)`.
   (main 을 소스로 쓰려면 Branch 를 `main` 으로 바꾸고, 아래 워크플로의 gh-pages 푸시 줄을 지우면 됩니다.
   현재는 Pickle 의 GitHub App 에 `pages` 권한이 없어 gh-pages 브랜치 푸시로 Pages 가 켜졌습니다.)
3. 자동 갱신: `.github/workflows/update-data.yml` 이 필요합니다. 이 저장소에는 같은 파일이
   **`ci/update-data.yml`** 로 들어 있습니다(Pickle 앱에 `Workflows` 권한이 없어 워크플로 경로로는 올릴 수 없었습니다).
   GitHub 웹에서 그 내용으로 `.github/workflows/update-data.yml` 을 만들면 매주 월 08:10 KST 에 자동 갱신됩니다.

## 자주 쓰는 확인

```bash
curl -sI https://ajihye-geetori.github.io/Spacejam/            # 배포 상태
gh api repos/ajihye-geetori/Spacejam/pages --jq '.status,.html_url'
```
