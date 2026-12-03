#!/usr/bin/env python3
"""삼삼엠투(33m2) 전국 매물 수집 — 목록 + 상세(평점·장기할인) 증분/순환.

공개 목록 API(GET https://web.33m2.co.kr/v1/use-auth/rooms)는 로그인 없이 호출된다.
- size 최대 100, page 최대 100 → 슬라이스당 10,000건 상한(넘으면 last=true 로 잘림).
  그래서 건물유형 12종 전국 슬라이스로 받고, 10,000건에 닿는 유형만 가격 구간으로 재분할한다.
- --verify 를 주면 시도 키워드 슬라이스로 한 번 더 훑어 누락이 없는지 교차 확인한다(느림).

상세 API(/rooms/{rid})에서는 평점·리뷰수·장기할인·보증금·청소비만 뽑아 저장한다.
임대인 이름(hostUser.name) 등 개인식별정보는 저장하지 않는다.

캐시(저장소에 함께 커밋해 다음 실행이 증분으로 돌게 함)
  data/rooms33/_cache.json  rid → [평점, 리뷰수, 4주할인%, 8주할인%, 보증금, 청소비, 확인일(epoch일), 사용료]
  data/rooms33/_prev.json   직전 실행의 rid → 주간사용료 (신규·제외·가격변동 계산용)

사용 예
  python3 scripts/fetch_33m2.py --list                  # 목록만 (약 1~2분)
  python3 scripts/fetch_33m2.py --details --limit 4000   # 상세 증분+순환 (하루치)
  python3 scripts/fetch_33m2.py --all                    # 목록 + 상세
  python3 scripts/fetch_33m2.py --details --full          # 상세 전체(최초 1회, 약 20분)
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import now_kst, today_kst  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(ROOT, "data", "rooms33")
CACHE_FILE = os.path.join(CACHE_DIR, "_cache.json")
PREV_FILE = os.path.join(CACHE_DIR, "_prev.json")
RAW_FILE = os.path.join(CACHE_DIR, "_listings.json")

BASE = "https://web.33m2.co.kr/v1/use-auth"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")

# 목록 API propertyTypes 코드 (응답의 propertyType 은 한글 라벨)
TYPES = [
    "OFFICETEL", "STUDIO", "APARTMENT", "VILLA", "DETACHED", "MIXED_USE",
    "GOSIWON", "SHARE_HOUSE", "HOTEL", "VACATION_HOME", "MOTEL", "GUEST_HOUSE",
]
# 가격 구간 재분할용 (원). 상한은 넉넉히.
FEE_BINS = [(0, 150000), (150001, 220000), (220001, 280000), (280001, 350000),
            (350001, 450000), (450001, 600000), (600001, 900000), (900001, 100000000)]
SIDOS = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종",
         "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"]

DETAIL_FIELDS = ("score", "reviews", "d4", "d8", "deposit", "clean", "day", "fee")


def _epoch_day():
    return int(time.time() // 86400)


def api(path, params=None, timeout=25, retries=4):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"API 실패 {url} :: {last}")


def sweep(params):
    """한 슬라이스를 끝까지 페이지네이션. (방 dict, 상한걸림 여부) 반환."""
    got = {}
    page = 1
    while True:
        p = dict(params)
        p.update({"size": 100, "page": page})
        rooms = api("/rooms", p)["data"]["rooms"]
        content = rooms.get("content") or []
        for it in content:
            got[it["rid"]] = it
        if rooms.get("last") or not content:
            # 결과 10,000건(100p×100)에서 last=true 로 잘리는 경우가 있어 용량으로도 판정한다.
            return got, len(got) >= 10000
        page += 1
        if page > 100:
            return got, True


def sweep_capped(params, depth=0):
    """상한(10,000)에 걸리면 시도 키워드로 재분할. (가격 구간은 호출 전에 이미 쪼개 둠)"""
    got, capped = sweep(params)
    if not capped:
        return got
    print(f"  ! 상한 도달 → 재분할: {params}", flush=True)
    out = {}
    if depth == 0:
        for sido in SIDOS:
            out.update(sweep_capped(dict(params, keyword=sido), depth + 1))
    else:  # 더 쪼갤 수단이 없으면 받은 것만 사용
        print(f"  !! 분할 불가, {len(got)}건만 사용: {params}", flush=True)
        out.update(got)
    return out


def collect_list(verify=False):
    """건물유형 × 가격구간 슬라이스(전부 독립)로 전국 목록을 받는다.

    유형 단독 슬라이스는 오피스텔처럼 10,000건 상한에 걸려 조용히 잘리므로
    처음부터 가격 구간으로 나눠 병렬 수집한다(각 슬라이스가 상한을 넘지 않음).
    """
    t0 = time.time()
    allrooms = {}
    per_type = {t: 0 for t in TYPES}
    slices = [{"propertyTypes": t, "sortBy": "RECENT", "minUsingFee": lo, "maxUsingFee": hi}
              for t in TYPES for lo, hi in FEE_BINS]
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(sweep_capped, s): s["propertyTypes"] for s in slices}
        for fut in cf.as_completed(futs):
            t = futs[fut]
            rooms = fut.result()
            per_type[t] += len(rooms)
            allrooms.update(rooms)
    for t in TYPES:
        print(f"  유형 {t:<13} {per_type[t]:>6}건", flush=True)
    print(f"슬라이스 합계 {sum(per_type.values())}건 / 중복제거 {len(allrooms)}건 "
          f"({time.time() - t0:.0f}s)", flush=True)

    if verify:
        t1 = time.time()
        extra = 0
        def job(pair):
            t, sido = pair
            got, _ = sweep({"propertyTypes": t, "keyword": sido, "sortBy": "RECENT"})
            return got
        pairs = [(t, s) for t in TYPES for s in SIDOS]
        with cf.ThreadPoolExecutor(max_workers=12) as ex:
            for got in ex.map(job, pairs):
                for rid, it in got.items():
                    if rid not in allrooms:
                        extra += 1
                        allrooms[rid] = it
        print(f"시도×유형 교차 확인: 추가 발견 {extra}건 → 총 {len(allrooms)}건 "
              f"({time.time() - t1:.0f}s)", flush=True)

    _save_listings(allrooms, per_type)
    return allrooms


def _save_listings(rooms, per_type=None):
    os.makedirs(CACHE_DIR, exist_ok=True)
    prev = _load(PREV_FILE, {})
    prev_rooms = prev.get("rooms") or {}
    today = today_kst()
    new = [rid for rid in rooms if str(rid) not in prev_rooms]
    gone = [rid for rid in prev_rooms if rid not in {str(k) for k in rooms}]
    changed = sum(1 for rid, it in rooms.items()
                  if str(rid) in prev_rooms and prev_rooms[str(rid)] != it.get("usingFee"))

    payload = {
        "meta": {"collected_at": now_kst(), "date": today, "count": len(rooms),
                 "per_type": per_type or {}, "source": "web.33m2.co.kr /v1/use-auth/rooms",
                 "diff": {"new": len(new), "gone": len(gone), "changed": changed}},
        "rooms": {str(rid): it for rid, it in rooms.items()},
    }
    tmp = RAW_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, RAW_FILE)

    # 직전 실행 스냅샷 갱신 (다음 실행의 신규·제외·가격변동 계산용)
    prev_payload = {"date": today, "count": len(rooms),
                    "rooms": {str(rid): it.get("usingFee") for rid, it in rooms.items()}}
    tmp = PREV_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(prev_payload, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, PREV_FILE)

    print(f"목록 저장 {len(rooms)}건 · 신규 {len(new)} · 제외 {len(gone)} · 가격변동 {changed} "
          f"→ {os.path.relpath(RAW_FILE, ROOT)}", flush=True)
    return {"new": len(new), "gone": len(gone), "changed": changed}


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def load_listings():
    data = _load(RAW_FILE, None)
    if data is None:
        return None
    rooms = {}
    for rid, it in (data.get("rooms") or {}).items():
        try:
            rooms[int(rid)] = it
        except ValueError:
            continue
    return {"meta": data.get("meta") or {}, "rooms": rooms}


def _detail_one(rid):
    d = api(f"/rooms/{rid}")["data"] or {}
    lt = {}
    for x in (d.get("longTermDiscounts") or []):
        try:
            lt[int(x.get("weeks"))] = int(x.get("discountRate") or 0)
        except (TypeError, ValueError):
            pass
    reviews = d.get("reviewList") or []
    return rid, [
        round(float(d.get("reviewScore") or 0), 2),
        len(reviews),
        lt.get(4, 0),
        lt.get(8, 0),
        int(d.get("deposit") or 0),
        int(d.get("cleanFee") or 0),
        _epoch_day(),
        int(d.get("usingFee") or 0),
    ]


def collect_details(listings, limit=4000, full=False, workers=12):
    rooms = listings["rooms"]
    cache = _load(CACHE_FILE, {}) or {}
    cache = {str(k): v for k, v in (cache.get("rooms") or cache or {}).items()}
    day = _epoch_day()

    missing, stale = [], []
    for rid, it in rooms.items():
        c = cache.get(str(rid))
        if not c:
            missing.append(rid)
            continue
        price_changed = len(c) > 7 and c[7] != it.get("usingFee")
        age = day - (c[6] if len(c) > 6 else 0)
        if price_changed or age >= (14 if not full else 9999):
            stale.append((age if not price_changed else 999, rid))
    # 신규 등록 매물 우선, 그 다음 오래된 것부터
    missing.sort(key=lambda rid: (0 if rooms[rid].get("isNew") else 1, rid))
    stale.sort(reverse=True)
    queue = missing + [rid for _, rid in stale]
    if not full and limit and len(queue) > limit:
        queue = queue[:limit]

    print(f"상세 대상 {len(queue)}건 (미수집 {len(missing)} · 오래됨 {len(stale)}) "
          f"→ 캐시 {len(cache)}건 보유", flush=True)
    if not queue:
        return

    done = 0
    failed = 0
    streak = 0
    stop = threading.Event()
    lock = threading.Lock()
    t0 = time.time()

    def work(rid):
        nonlocal done, failed, streak
        if stop.is_set():
            return False
        try:
            k, v = _detail_one(rid)
            with lock:
                cache[str(k)] = v
                streak = 0
            return True
        except Exception:  # noqa: BLE001
            with lock:
                failed += 1
                streak += 1
                # 연속 실패가 이어지면 서버가 우리를 막은 것 — 더 두들기지 않고 멈춘다.
                if streak >= 25:
                    stop.set()
            return False

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, rid) for rid in queue]
        for i, fut in enumerate(cf.as_completed(futs), 1):
            if fut.result():
                done += 1
            if stop.is_set():
                ex.shutdown(wait=False, cancel_futures=True)
                break
            if i % 400 == 0:
                # 작업 스레드가 cache를 계속 수정하므로, 저장은 스냅샷을 떠서 한다.
                with lock:
                    _save_cache(dict(cache), rooms)
                el = time.time() - t0
                print(f"  {i}/{len(queue)}건 · {i / max(el, 1e-9):.1f}건/s · 실패 {failed}", flush=True)

    _save_cache(cache, rooms)
    print(f"상세 완료 {done}건 (실패 {failed}) · {time.time() - t0:.0f}s "
          f"→ 캐시 {len(cache)}건" + (" · 연속 실패로 중단(서버 제한 추정, 다음 실행에서 이어짐)" if stop.is_set() else ""), flush=True)


def _save_cache(cache, rooms):
    os.makedirs(CACHE_DIR, exist_ok=True)
    meta = {
        "updated_at": now_kst(),
        "rooms_in_cache": len(cache),
        "listings": len(rooms),
        "fields": list(DETAIL_FIELDS),
        "note": "rid → [평점, 리뷰수, 4주할인%, 8주할인%, 보증금, 청소비, 확인일(epoch일), 주간사용료]. 개인정보 미포함.",
    }
    payload = {"meta": meta, "rooms": cache}
    tmp = CACHE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, CACHE_FILE)


def main():
    ap = argparse.ArgumentParser(description="삼삼엠투 전국 매물 수집")
    ap.add_argument("--list", action="store_true", help="목록만 수집")
    ap.add_argument("--details", action="store_true", help="상세만 수집(기존 목록 기준)")
    ap.add_argument("--all", action="store_true", help="목록 + 상세")
    ap.add_argument("--full", action="store_true", help="상세를 전체 재수집(최초 1회용)")
    ap.add_argument("--verify", action="store_true", help="시도×유형 교차 확인까지 수행(느림)")
    ap.add_argument("--limit", type=int, default=2500, help="한 번에 받을 상세 건수(기본 2500 · 많이 받으면 서버가 10~15분 차단)")
    ap.add_argument("--workers", type=int, default=8, help="상세 동시 요청 수(기본 8 · 12 이상은 차단 위험)")
    args = ap.parse_args()
    if not (args.list or args.details or args.all):
        ap.print_help()
        return

    if args.list or args.all:
        collect_list(verify=args.verify)
    if args.details or args.all:
        listings = load_listings()
        if not listings:
            print("수집된 목록이 없습니다. 먼저 --list 로 목록을 받으세요.", file=sys.stderr)
            sys.exit(1)
        collect_details(listings, limit=args.limit, full=args.full, workers=args.workers)


if __name__ == "__main__":
    main()
