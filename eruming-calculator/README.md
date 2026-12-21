# 에루밍 Vol.2 · 구매자 전용 수익률 계산기

단기임대 매물을 임장 가기 전에 숫자로 거르는 모바일 계산기입니다.
입장 코드(SHA-256 해시로만 보관, 코드는 구매 안내로만 전달)를 넣어야 열립니다.

- 배포 주소: https://ajihye-geotori.github.io/Spacejam/eruming-calculator/
- 원본 작업본: `/workspace/eruming-calculator/index.html` (이 파일과 동일)
- 코드 변경: `index.html` 상단 스크립트의 `CODE_HASH` 값 교체
  ```sh
  printf '새코드' | shasum -a 256
  ```

이 폴더는 이 계산기만 담습니다. 상위 `index.html`(숙박업 동향 대시보드)과 `data/`, `scripts/`에는 영향이 없습니다.
