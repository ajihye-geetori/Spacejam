#!/usr/bin/env python3
"""삼삼엠투 수집 원본 → 웹앱용 경량 JSON.

입력
  data/rooms33/_listings.json  목록 수집 원본(fetch_33m2.py 산출, 저장소에는 올리지 않음)
  data/rooms33/_cache.json     상세 캐시(평점·장기할인 등)
출력
  data/rooms33/summary.json          KPI · 지역/유형/가격/평점 집계 · 전국 상위 건물
  data/rooms33/rooms-<시도>.json      시도별 매물·건물 목록(검색·필터용, 지연 로딩)

개인정보(임대인 이름 등)는 원본 수집 단계에서 버리므로 여기에도 없다.
"""
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import now_kst, save_json, load_json  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "rooms33")
SRC = os.path.join(OUT, "_listings.json")
CACHE = os.path.join(OUT, "_cache.json")

# 원본 state 표기 → (코드, 표시명)
SIDO = {
    "서울특별시": ("seoul", "서울"),
    "부산광역시": ("busan", "부산"),
    "대구광역시": ("daegu", "대구"),
    "인천광역시": ("incheon", "인천"),
    "광주광역시": ("gwangju", "광주"),
    "대전광역시": ("daejeon", "대전"),
    "울산광역시": ("ulsan", "울산"),
    "세종특별자치시": ("sejong", "세종"),
    "경기도": ("gyeonggi", "경기"),
    "강원도": ("gangwon", "강원"),
    "강원특별자치도": ("gangwon", "강원"),
    "충청북도": ("chungbuk", "충북"),
    "충청남도": ("chungnam", "충남"),
    "전라북도": ("jeonbuk", "전북"),
    "전북특별자치도": ("jeonbuk", "전북"),
    "전라남도": ("jeonnam", "전남"),
    "경상북도": ("gyeongbuk", "경북"),
    "경상남도": ("gyeongnam", "경남"),
    "제주특별자치도": ("jeju", "제주"),
    # 2026 행정통합: 광주광역시·전라남도가 하나의 state 로 내려온다
    "전남광주통합특별시": ("gwangju", "광주"),
}
GWANGJU_GU = {"동구", "서구", "남구", "북구", "광산구"}
SIDO_ORDER = ["서울", "경기", "인천", "부산", "대구", "광주", "전남", "대전", "울산", "세종",
              "강원", "충북", "충남", "전북", "경북", "경남", "제주", "기타"]

TYPE_ORDER = ["오피스텔", "원룸건물", "단독주택", "아파트", "연립빌라", "고시원", "상가주택",
              "쉐어하우스", "호텔", "펜션", "모텔여관", "게스트하우스"]
TYPE_ALIAS = {"모텔·여관": "모텔여관", "모텔/여관": "모텔여관", "단독/다가구": "단독주택"}

WEEK_BUCKETS = [(0, 100000, "10만 미만"), (100000, 150000, "10~15만"), (150000, 200000, "15~20만"),
                (200000, 250000, "20~25만"), (250000, 300000, "25~30만"), (300000, 400000, "30~40만"),
                (400000, 500000, "40~50만"), (500000, 700000, "50~70만"), (700000, 10 ** 9, "70만 이상")]
M4_BUCKETS = [(0, 400000, "40만 미만"), (400000, 600000, "40~60만"), (600000, 800000, "60~80만"),
              (800000, 1000000, "80~100만"), (1000000, 1300000, "100~130만"),
              (1300000, 1600000, "130~160만"), (1600000, 2000000, "160~200만"),
              (2000000, 10 ** 12, "200만 이상")]
RATING_BUCKETS = [(4.5, 5.01, "4.5 이상"), (4.3, 4.5, "4.3~4.5"), (4.0, 4.3, "4.0~4.3"),
                  (0, 4.0, "4.0 미만")]

FLOOR_RE = re.compile(r"\s*(지하\s*)?\d+\s*(층|호)\s*$")
DONG_RE = re.compile(r"\s*\d+\s*동\s*$")


def norm_addr(a):
    a = re.sub(r"\s+", " ", str(a or "")).strip()
    for _ in range(3):
        before = a
        a = FLOOR_RE.sub("", a).strip()
        a = DONG_RE.sub("", a).strip()
        if a == before:
            break
    return a


def region_of(r, addr):
    st = (r.get("state") or "").strip()
    pv = (r.get("province") or "").strip()
    if st == "전남광주통합특별시":
        st = "광주광역시" if pv in GWANGJU_GU else "전라남도"
    if st == "세종특별자치시" and not pv:
        parts = addr.split()
        pv = parts[1] if len(parts) > 1 else "세종시"
    code, name = SIDO.get(st, ("etc", "기타"))
    return st, code, name, pv or "기타"


def median(vals):
    if not vals:
        return None
    v = sorted(vals)
    n = len(v)
    mid = n // 2
    return v[mid] if n % 2 else round((v[mid - 1] + v[mid]) / 2)


def q(vals, p):
    if not vals:
        return None
    v = sorted(vals)
    i = min(len(v) - 1, max(0, round(p / 100 * (len(v) - 1))))
    return v[i]


def mean(vals):
    return round(sum(vals) / len(vals), 2) if vals else None


def bucket_counts(values, buckets):
    out = [[label, 0] for _, _, label in buckets]
    for v in values:
        for i, (lo, hi, _) in enumerate(buckets):
            if lo <= v < hi:
                out[i][1] += 1
                break
    return out


def main():
    raw = load_json(SRC)
    if not raw:
        # 수집이 막혔거나(403) 아직 안 돌았을 때: 기존 배포 데이터를 그대로 두고 정상 종료한다.
        print("수집 원본(data/rooms33/_listings.json)이 없습니다. 기존 집계를 유지합니다.", file=sys.stderr)
        return
    cache = (load_json(CACHE, {}) or {}).get("rooms", {}) or {}
    rooms_in = raw.get("rooms") or {}
    meta = raw.get("meta") or {}

    parsed = []
    skipped = 0
    for rid, r in rooms_in.items():
        addr = norm_addr(r.get("addrLot"))
        if not addr:
            skipped += 1
            continue
        st, code, sname, pv = region_of(r, addr)
        fee = int(r.get("usingFee") or 0)
        mgmt = int(r.get("mgmtFee") or 0)
        if fee <= 0:
            skipped += 1
            continue
        t = TYPE_ALIAS.get(r.get("propertyType") or "", r.get("propertyType") or "기타")
        c = cache.get(str(rid)) or []
        score = float(c[0]) if len(c) > 0 else 0.0
        reviews = int(c[1]) if len(c) > 1 else 0
        d4 = int(c[2]) if len(c) > 2 else 0
        has_detail = len(c) > 0
        fee4 = round((fee * (100 - d4) / 100 + mgmt) * 4)
        parsed.append({
            "rid": int(rid), "addr": addr, "sido": sname, "code": code, "sigungu": pv,
            "type": t, "fee": fee, "mgmt": mgmt, "fee4": fee4, "d4": d4,
            "pyeong": int(r.get("pyeongSize") or 0), "room": int(r.get("roomCnt") or 0),
            "name": (r.get("roomName") or "").strip()[:70],
            "score": score if reviews else 0.0, "reviews": reviews,
            "detail": has_detail, "new": bool(r.get("isNew")), "super": bool(r.get("isSuperHost")),
        })

    # ── 건물 단위 묶기 ─────────────────────────────────────
    by_b = defaultdict(list)
    for p in parsed:
        by_b[p["addr"]].append(p)
    buildings = {}
    for addr, rows in by_b.items():
        fees = [x["fee"] for x in rows]
        fees4 = [x["fee4"] for x in rows]
        scored = [x["score"] for x in rows if x["reviews"]]
        buildings[addr] = {
            "addr": addr, "n": len(rows), "med": median(fees), "min": min(fees), "max": max(fees),
            "med4": median(fees4), "score": mean(scored), "scored": len(scored),
            "sido": rows[0]["sido"], "code": rows[0]["code"], "sigungu": rows[0]["sigungu"],
            "types": list({x["type"] for x in rows}),
        }

    # ── 집계 ───────────────────────────────────────────────
    def agg(rows):
        fees = [x["fee"] for x in rows]
        fees4 = [x["fee4"] for x in rows]
        scored = [x["score"] for x in rows if x["reviews"]]
        addrs = {x["addr"] for x in rows}
        multi = {a for a in addrs if buildings[a]["n"] >= 2}
        inmulti = sum(1 for x in rows if buildings[x["addr"]]["n"] >= 2)
        return {
            "rooms": len(rows), "buildings": len(addrs), "multi2": len(multi),
            "multi_rooms": inmulti,
            "med": median(fees), "p25": q(fees, 25), "p75": q(fees, 75),
            "med4": median(fees4), "p25_4": q(fees4, 25), "p75_4": q(fees4, 75),
            "avg_score": mean(scored), "scored": len(scored),
        }

    by_sido = defaultdict(list)
    by_sigungu = defaultdict(list)
    by_type = defaultdict(list)
    for p in parsed:
        by_sido[p["sido"]].append(p)
        by_sigungu[(p["sido"], p["sigungu"])].append(p)
        by_type[p["type"]].append(p)

    total = agg(parsed)
    sido_rows = []
    for name in SIDO_ORDER:
        rows = by_sido.get(name)
        if not rows:
            continue
        a = agg(rows)
        a.update({"name": name, "code": rows[0]["code"]})
        sido_rows.append(a)

    sigungu_rows = {}
    for (sname, sig), rows in by_sigungu.items():
        a = agg(rows)
        sigungu_rows[f"{sname} {sig}"] = [a["rooms"], a["buildings"], a["multi2"],
                                          a["med"], a["med4"], a["avg_score"], a["scored"]]

    type_rows = []
    for t in TYPE_ORDER + sorted(set(by_type) - set(TYPE_ORDER)):
        rows = by_type.get(t)
        if not rows:
            continue
        a = agg(rows)
        a["name"] = t
        type_rows.append(a)

    top = sorted((b for b in buildings.values() if b["n"] >= 2),
                 key=lambda b: (-b["n"], -b["max"]))
    top_buildings = [[b["addr"], b["sido"], b["sigungu"], b["n"], b["min"], b["max"], b["med"],
                      b["med4"], b["score"], b["scored"]] for b in top[:120]]

    diff = meta.get("diff") or {}
    summary = {
        "meta": {
            "collected_at": meta.get("collected_at") or now_kst(),
            "base_date": meta.get("date"),
            "generated_at": now_kst(),
            "room_total_raw": len(rooms_in),
            "skipped": skipped,
            "source": "삼삼엠투(33m2) 공개 매물 목록 API (web.33m2.co.kr)",
            "source_url": "https://web.33m2.co.kr/guest/search",
            "detail_covered": sum(1 for p in parsed if p["detail"]),
            "price_basis": "1주 = 주간 임대료(관리비 별도). 4주 총액 = (주간 임대료 × (1 − 장기할인율) + 관리비) × 4. 장기할인 정보가 없는 매물은 정가 기준.",
            "note": "예약현황(예약률)은 로그인 세션이 필요한 API라 포함하지 않았습니다. 특정 지역·건물은 요청 시 별도 조회합니다.",
            "types": [t["name"] for t in type_rows],
            "privacy": "임대인 이름 등 개인식별정보는 수집·저장하지 않습니다.",
        },
        "kpi": {
            "rooms": total["rooms"], "buildings": total["buildings"],
            "multi2": total["multi2"], "multi_rooms": total["multi_rooms"],
            "multi_share": round(total["multi_rooms"] / max(total["rooms"], 1) * 100, 1),
            "med": total["med"], "p25": total["p25"], "p75": total["p75"],
            "med4": total["med4"], "p25_4": total["p25_4"], "p75_4": total["p75_4"],
            "avg_score": total["avg_score"], "scored": total["scored"],
            "new": diff.get("new"), "gone": diff.get("gone"), "changed": diff.get("changed"),
        },
        "sido": sido_rows,
        "sigungu": sigungu_rows,
        "types": type_rows,
        "buckets": {
            "week": bucket_counts([p["fee"] for p in parsed], WEEK_BUCKETS),
            "month4": bucket_counts([p["fee4"] for p in parsed], M4_BUCKETS),
        },
        "ratings": {
            "dist": bucket_counts([p["score"] for p in parsed if p["reviews"]], RATING_BUCKETS),
            "scored": total["scored"], "avg": total["avg_score"],
        },
        "topBuildings": top_buildings,
    }
    save_json(os.path.join(OUT, "summary.json"), summary)
    print(f"summary.json · 매물 {total['rooms']:,} · 건물 {total['buildings']:,} · "
          f"2실+ 건물 {total['multi2']:,} · 1주 중앙값 {total['med']:,}원 · "
          f"4주 중앙값 {total['med4']:,}원 · 평점보유 {total['scored']:,}")

    # ── 시도별 파일 ────────────────────────────────────────
    type_index = {t["name"]: i for i, t in enumerate(type_rows)}
    made = []
    for s in sido_rows:
        code = s["code"] if s["name"] != "전남" else "jeonnam"
        rows = by_sido[s["name"]]
        addr_list = sorted({p["addr"] for p in rows})
        bidx = {a: i for i, a in enumerate(addr_list)}
        b_arr = []
        for a in addr_list:
            b = buildings[a]
            tokens = a.split(" ", 1)
            if len(tokens) > 1 and (tokens[0] in SIDO or tokens[0].endswith(
                    ("특별시", "광역시", "특별자치시", "특별자치도", "도"))):
                name = tokens[1]
            else:
                name = a
            b_arr.append([name, b["n"], b["med"], b["min"], b["max"], b["med4"],
                          b["score"], b["scored"]])
        r_arr = []
        for p in sorted(rows, key=lambda x: (-buildings[x["addr"]]["n"], x["fee"])):
            flags = (1 if p["new"] else 0) | (2 if p["super"] else 0) | (4 if p["detail"] else 0)
            r_arr.append([p["rid"], bidx[p["addr"]], p["name"], type_index.get(p["type"], 0),
                          p["fee"], p["mgmt"], p["pyeong"], p["room"], p["score"],
                          p["reviews"], p["fee4"], p["d4"], flags])
        fname = f"rooms-{code}.json"
        save_json(os.path.join(OUT, fname), {
            "code": code, "name": s["name"], "count": len(r_arr),
            "sigungu": sorted({p["sigungu"] for p in rows}),
            "buildings": b_arr, "rooms": r_arr,
        })
        made.append((fname, len(r_arr)))

    # 시도 코드가 겹치지 않는지 확인 (전남/광주 분리)
    print("시도 파일: " + ", ".join(f"{f}({n:,})" for f, n in made))
    total_size = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print(f"data/rooms33 전체 {total_size / 1024 / 1024:.1f}MB")


if __name__ == "__main__":
    main()
