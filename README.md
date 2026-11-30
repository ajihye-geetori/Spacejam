# 숙박업 인허가 레이더 (Lodging Radar)

호스텔업·한옥체험업·외국인관광도시민박업의 **신규 등록 현황**과 **관광숙박업 제도 동향**(입법예고·법령해석례·자치법규)을
한 화면에서 보는 정적 웹앱입니다. 빌드 도구 없이 `index.html` + `styles.css` + `app.js` + `data/*.json` 만으로 동작하며,
GitHub Pages에 그대로 올릴 수 있습니다.

- 배포 주소: **https://ajihye-geetori.github.io/Spacejam/**
- 저장소: `ajihye-geetori/Spacejam` (public) — GitHub Pages 는 `gh-pages` 브랜치 루트를 배포합니다.
- 화면: ① 숙박업 신규 등록 현황 ② 주간 비교 ③ 제도 자료실
- 갱신: GitHub Actions 주 1회(월 08:10 KST) 자동 수집 · 커밋 (`.github/workflows/update-data.yml`)

## 데이터 출처 (모두 공개 원문)

| 구분 | 출처 | 수집 스크립트 |
| --- | --- | --- |
| 인허가 등록 | 한국관광공사 **세이프스테이** 「민박업소 인허가 정보 조회」 — 원천: 행정안전부 지방행정인허가데이터 (`data.go.kr` 15044967 관광숙박업 / 15045085 한옥체험업 / 15044966 외국인관광도시민박업) | `scripts/fetch_lodging.py` |
| 입법예고 | **국민참여입법센터** (`opinion.lawmaking.go.kr`) | `scripts/fetch_policy.py` |
| 법령해석례·자치법규·현행 법령 | **국가법령정보센터** (`law.go.kr`) | `scripts/fetch_policy.py` |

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
```

- `fetch_lodging.py --full` : 상세(주소)까지 전체 재수집
- `fetch_lodging.py --list-only` : 목록만 갱신
- `fetch_policy.py --only notices|interps|ords|laws` : 단계별 실행 후 `--merge`
- 중단 후 다시 실행하면 상세 캐시(`data/_detail_cache.json`, 저장소에는 올리지 않음)부터 이어서 수집합니다.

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
