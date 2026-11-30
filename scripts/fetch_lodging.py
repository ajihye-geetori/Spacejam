#!/usr/bin/env python3
"""숙박업(호스텔업·한옥체험업·외국인관광도시민박업) 인허가 데이터 수집기.

출처
  - 한국관광공사 세이프스테이 「민박업소 인허가 정보 조회」
    https://safestay.visitkorea.or.kr/usr/mbkinfo/mbkinfo/mbkInfoSelectList.kto
    (행정안전부 지방행정인허가데이터를 관광공사가 서비스하는 공식 조회 화면.
     data.go.kr 파일데이터 15044967 / 15045085 / 15044966 과 같은 원천)
  - 업소별 상세(주소·인허가번호)는 같은 사이트의 상세 조회 화면에서 가져온다.

사용
  python3 scripts/fetch_lodging.py                # 증분 수집 (기존 상세 캐시 재사용)
  python3 scripts/fetch_lodging.py --full         # 상세 전체 재수집
  python3 scripts/fetch_lodging.py --list-only    # 목록만 (상세 캐시 유지)
  python3 scripts/fetch_lodging.py --max-details 1500   # 상세를 1500건만 (재실행하면 이어서)
"""
import argparse
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (DEFAULT_HEADERS, clean, http_get, load_json, now_kst,  # noqa: E402
                    save_json, strip_tags, today_kst)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

BASE = "https://safestay.visitkorea.or.kr"
LIST_URL = BASE + "/usr/mbkinfo/mbkinfo/mbkInfoSelectList.kto"
DETAIL_URL = BASE + "/usr/mbkinfo/mbkinfo/mbkInfoSelectDetail.kto"

TYPE_CODES = {"2": "외국인관광도시민박업", "3": "한옥체험업", "4": "호스텔업"}


def parse_list(html, type_cd):
    """목록 HTML → 레코드 목록."""
    out, seen = [], set()
    for blk in html.split("fnSelectDetail(")[1:]:
        blk = blk.split("fnSelectDetail(")[0]
        m = re.match(r"(\d+)", blk)
        if not m:
            continue
        sn = int(m.group(1))
        if sn in seen:
            continue

        def grab(pattern):
            mm = re.search(pattern, blk, re.S)
            return clean(strip_tags(mm.group(1))) if mm else ""

        name = grab(r'<div class="list-subject">.*?<p>(.*?)</p>')
        if not name:
            continue
        seen.add(sn)
        out.append({
            "id": sn,
            "name": name,
            "type": TYPE_CODES.get(str(type_cd), grab(r"<b>민박업종</b>\s*<p>(.*?)</p>")),
            "region": grab(r"<dd><p>(.*?)</p></dd>"),
            "permit_date": grab(r"<b>인허가일자</b>\s*<p>(.*?)</p>"),
            "status": grab(r"<b>영업상태</b>\s*<p>(.*?)</p>"),
        })
    return out


def fetch_type(type_cd, page_unit=1000, max_pages=40, verbose=True):
    records, total, page, seen = [], None, 1, set()
    while page <= max_pages:
        html = http_get(LIST_URL, {
            "currentMenuSn": "16",
            "searchLodgeTypeCd": str(type_cd),
            "pageIndex": str(page),
            "pageUnit": str(page_unit),
        }, referer=BASE + "/usr/mbkinfo/mbkinfo/mbkInfoSelectList.kto?currentMenuSn=16")
        if total is None:
            m = re.search(r"총 게시물 <strong>([\d,]+)</strong>", html)
            total = int(m.group(1).replace(",", "")) if m else 0
        rows = [r for r in parse_list(html, type_cd) if r["id"] not in seen]
        for r in rows:
            seen.add(r["id"])
        records.extend(rows)
        if verbose:
            print(f"  · {TYPE_CODES[str(type_cd)]} p{page}: +{len(rows)} (누적 {len(records)}/{total})")
        if not rows or len(records) >= total:
            break
        page += 1
        time.sleep(0.4)
    return records, total


def parse_detail(html):
    """상세 화면의 항목(민박업소명/주소/인허가번호/일자/영업상태/지역)."""
    fields = {}
    box = re.search(r'<div class="check-info-box">(.*?)<div class="button-box', html, re.S)
    seg = box.group(1) if box else html
    for li in re.findall(r"<li[^>]*>(.*?)</li>", seg, re.S):
        m = re.search(r"<strong>(.*?)</strong>\s*<p>(.*?)</p>", li, re.S)
        if not m:
            continue
        key = clean(strip_tags(m.group(1)))
        if key:
            fields[key] = clean(strip_tags(m.group(2)))
    return fields


def fetch_detail(sn, retries=2):
    data = urllib.parse.urlencode({"lodgeSn": str(sn), "currentMenuSn": "16"}).encode()
    hdrs = dict(DEFAULT_HEADERS)
    hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    hdrs["Referer"] = LIST_URL + "?currentMenuSn=16"
    last = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(DETAIL_URL, data=data, headers=hdrs)
            with urllib.request.urlopen(req, timeout=40) as resp:
                return parse_detail(resp.read().decode("utf-8", errors="replace"))
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(0.5)
    raise RuntimeError(f"detail {sn}: {last}")


def normalize_status(s):
    s = s or ""
    if "영업" in s and "정상" in s:
        return "영업중"
    if "폐업" in s:
        return "폐업"
    if "휴업" in s:
        return "휴업"
    if "취소" in s:
        return "등록취소"
    return s or "미상"


def split_region(region):
    parts = (region or "").split()
    return (parts[0], " ".join(parts[1:])) if parts else ("", "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="상세까지 전부 다시 수집")
    ap.add_argument("--list-only", action="store_true", help="목록만 갱신")
    ap.add_argument("--details-since", default="2023-01-01",
                    help="이 날짜 이후 인허가 건만 상세(주소) 수집")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--max-details", type=int, default=0,
                    help="한 번에 상세 조회할 최대 건수(0=제한 없음). 재실행하면 이어서 수집")
    ap.add_argument("--no-list", action="store_true",
                    help="목록을 다시 긁지 않고 기존 registrations.json 의 목록을 사용")
    ap.add_argument("--page-unit", type=int, default=2000)
    args = ap.parse_args()

    os.makedirs(DATA, exist_ok=True)
    prev_path = os.path.join(DATA, "registrations.json")
    prev = load_json(prev_path, {}) or {}

    if args.no_list:
        all_rows = [{"id": r["id"], "name": r["name"], "type": r["type"],
                     "region": (r["sido"] + " " + r["sigungu"]).strip(),
                     "permit_date": r["permit_date"], "status": r["status"]}
                    for r in prev.get("records", [])]
        totals = {}
        print(f"[1/3] 목록 재사용: {len(all_rows):,}건")
    else:
        print("[1/3] 목록 수집 (세이프스테이 · 한국관광공사)")
        all_rows, totals = [], {}
        for code in ("4", "3", "2"):
            rows, total = fetch_type(code, page_unit=args.page_unit)
            totals[code] = total
            all_rows.extend(rows)
        print(f"  → 총 {len(all_rows):,}건 (사이트 표기 합계 {sum(totals.values()):,}건)")

    cache_path = os.path.join(DATA, "_detail_cache.json")
    cache = {} if args.full else {int(k): v for k, v in (load_json(cache_path, {}) or {}).items()}
    for r in prev.get("records", []):          # 이전 결과의 주소를 캐시로 승계
        if r.get("address") and r["id"] not in cache:
            cache[r["id"]] = {"주소": r["address"],
                              "지방행정데이터인허가번호": r.get("permit_no", ""),
                              "지방행정데이터인허가일자": r.get("permit_date", ""),
                              "영업상태": r.get("status", "")}

    if not args.list_only:
        date_map = {r["id"]: r["permit_date"] for r in all_rows}
        need = [r["id"] for r in all_rows
                if r["permit_date"] >= args.details_since
                and (args.full or not (cache.get(r["id"]) or {}).get("주소"))]
        need.sort(key=lambda i: date_map.get(i, ""), reverse=True)
        if args.max_details:
            need = need[:args.max_details]
        print(f"[2/3] 상세(주소·인허가번호) 수집 대상 {len(need):,}건")
        done = 0
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            futs = {ex.submit(fetch_detail, sn): sn for sn in need}
            for fut in as_completed(futs):
                sn = futs[fut]
                try:
                    cache[sn] = fut.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"  ! 상세 실패 {sn}: {exc}")
                done += 1
                if done % 300 == 0:
                    save_json(cache_path, {str(k): v for k, v in cache.items()})
                    print(f"  · 상세 {done:,}/{len(need):,}")
        save_json(cache_path, {str(k): v for k, v in cache.items()})
        print(f"  → 상세 조회 {done:,}건 완료")

    detail_map = cache

    records = []
    for r in all_rows:
        sido, sigungu = split_region(r["region"])
        d = detail_map.get(r["id"], {}) or {}
        rec = {
            "id": r["id"],
            "name": r["name"],
            "type": r["type"],
            "sido": sido,
            "sigungu": sigungu,
            "permit_date": d.get("지방행정데이터인허가일자") or r["permit_date"],
            "status": normalize_status(d.get("영업상태") or r["status"]),
            "address": d.get("주소", ""),
            "permit_no": d.get("지방행정데이터인허가번호", ""),
        }
        records.append(rec)

    records.sort(key=lambda x: (x["permit_date"] or "", x["id"]), reverse=True)
    with_addr = sum(1 for r in records if r["address"])
    out = {
        "meta": {
            "source": "한국관광공사 세이프스테이 · 민박업소 인허가 정보 조회",
            "source_url": LIST_URL + "?currentMenuSn=16",
            "upstream": "행정안전부 지방행정인허가데이터 (data.go.kr 15044967 · 15045085 · 15044966)",
            "collected_at": now_kst(),
            "base_date": today_kst(),
            "types": list(TYPE_CODES.values()),
            "totals_by_type": {TYPE_CODES[k]: v for k, v in totals.items()} if totals else (prev.get("meta", {}) or {}).get("totals_by_type", {}),
            "record_count": len(records),
            "with_address": with_addr,
            "note": "영업상태·인허가일자는 원천 지방행정인허가데이터 기준. 주소는 2023-01-01 이후 등록 건부터 수집.",
        },
        "records": records,
    }
    save_json(prev_path, out)
    print(f"[3/3] 저장 완료 → {prev_path} ({len(records):,}건, 주소 {with_addr:,}건)")

    snap_dir = os.path.join(DATA, "snapshots")
    os.makedirs(snap_dir, exist_ok=True)
    sig = {str(r["id"]): f'{r["permit_date"]}|{r["status"]}|{r["name"]}' for r in records}
    snap = {"date": today_kst(), "collected_at": out["meta"]["collected_at"],
            "count": len(records), "signatures": sig}
    save_json(os.path.join(snap_dir, f"registrations-{today_kst()}.json"), snap)
    print(f"  스냅샷 → data/snapshots/registrations-{today_kst()}.json")


if __name__ == "__main__":
    main()
