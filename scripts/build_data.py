#!/usr/bin/env python3
"""수집 원본(data/registrations.json, data/policies.json)을 웹앱용 집계 파일로 변환.

산출물
  data/summary.json        연도·월·업종·지역 집계 + 메타
  data/records-<연도>.json  연도별 등록 업소 목록 (검색·상세용)
  data/weekly.json         최근 16주 주간 비교 (신규 등록 / 공식 발표 / 스냅샷 차이)
"""
import datetime as dt
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_json, now_kst, save_json, today_kst  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

TYPE_ORDER = ["호스텔업", "한옥체험업", "외국인관광도시민박업"]
TYPE_CODE = {t: i for i, t in enumerate(TYPE_ORDER)}
STATUS_ORDER = ["영업중", "휴업", "폐업", "등록취소", "미상"]
WEEK_COUNT = 16


def month_index(date_str):
    try:
        y, m = int(date_str[:4]), int(date_str[5:7])
        return y, m
    except Exception:  # noqa: BLE001
        return None


def build():
    reg = load_json(os.path.join(DATA, "registrations.json"), {}) or {}
    pol = load_json(os.path.join(DATA, "policies.json"), {}) or {}
    records = reg.get("records", [])
    base_date = reg.get("meta", {}).get("base_date") or today_kst()

    monthly = defaultdict(lambda: [[0] * 12 for _ in TYPE_ORDER])       # 전국
    monthly_seoul = defaultdict(lambda: [[0] * 12 for _ in TYPE_ORDER])  # 서울
    district = defaultdict(lambda: defaultdict(lambda: [[0] * 12 for _ in TYPE_ORDER]))
    year_total = defaultdict(lambda: [0] * len(TYPE_ORDER))
    status_count = defaultdict(lambda: [0] * len(STATUS_ORDER))
    sido_count = defaultdict(int)
    sigungu_counts = defaultdict(int)
    all_types_present = set()

    years = set()
    for r in records:
        y, m = month_index(r.get("permit_date", ""))
        if not y:
            continue
        years.add(y)
        ti = TYPE_CODE.get(r["type"])
        if ti is None:
            continue
        all_types_present.add(r["type"])
        mi = m - 1
        monthly[y][ti][mi] += 1
        year_total[y][ti] += 1
        status_count[y][STATUS_ORDER.index(r["status"]) if r["status"] in STATUS_ORDER else 4] += 1
        sido_count[r["sido"]] += 1
        key = f'{r["sido"]} {r["sigungu"]}'.strip()
        sigungu_counts[key] += 1
        if r["sido"].startswith("서울"):
            monthly_seoul[y][ti][mi] += 1
        district[y][key][ti][mi] += 1

    # 전국 자치구 표는 시군구 단위 전체를 담되, 표시는 상위 지역만
    summary = {
        "meta": {
            "base_date": base_date,
            "collected_at": reg.get("meta", {}).get("collected_at"),
            "source": reg.get("meta", {}).get("source"),
            "source_url": reg.get("meta", {}).get("source_url"),
            "upstream": reg.get("meta", {}).get("upstream"),
            "note": reg.get("meta", {}).get("note"),
            "record_count": len(records),
            "with_address": reg.get("meta", {}).get("with_address"),
            "policies_collected_at": pol.get("meta", {}).get("collected_at"),
        },
        "types": TYPE_ORDER,
        "statuses": STATUS_ORDER,
        "years": sorted(years, reverse=True),
        "yearTotal": {str(y): v for y, v in sorted(year_total.items(), reverse=True)},
        "monthly": {str(y): v for y, v in sorted(monthly.items(), reverse=True)},
        "monthlySeoul": {str(y): v for y, v in sorted(monthly_seoul.items(), reverse=True)},
        "district": {str(y): {k: v for k, v in d.items()} for y, d in sorted(district.items(), reverse=True)},
        "statusCount": {str(y): v for y, v in sorted(status_count.items(), reverse=True)},
        "sidoCount": dict(sorted(sido_count.items(), key=lambda x: -x[1])),
        "sigunguTop": sorted(sigungu_counts.items(), key=lambda x: -x[1])[:40],
    }
    save_json(os.path.join(DATA, "summary.json"), summary)
    print(f"summary.json  {os.path.getsize(os.path.join(DATA, 'summary.json'))/1024:.0f} KB")

    # 연도별 목록
    by_year = defaultdict(list)
    for r in records:
        y = (r.get("permit_date") or "")[:4]
        if not y:
            continue
        by_year[y].append([
            r["id"], r["name"], TYPE_CODE.get(r["type"], -1), r["sido"], r["sigungu"],
            r["permit_date"], STATUS_ORDER.index(r["status"]) if r["status"] in STATUS_ORDER else 4,
            r.get("address", ""), r.get("permit_no", ""),
        ])
    for y, rows in by_year.items():
        rows.sort(key=lambda x: (x[5], x[0]), reverse=True)
        path = os.path.join(DATA, f"records-{y}.json")
        save_json(path, {"year": y, "count": len(rows),
                         "cols": ["id", "name", "type", "sido", "sigungu", "date", "status", "addr", "pno"],
                         "rows": rows})
        print(f"records-{y}.json  {os.path.getsize(path)/1024:.0f} KB ({len(rows):,}건)")

    KEY = ("숙박", "호스텔", "한옥", "민박", "관광진흥법")

    # ---------------- 주간 비교
    base = dt.date.fromisoformat(base_date)
    monday = base - dt.timedelta(days=base.weekday())
    weeks = []
    snap_dir = os.path.join(DATA, "snapshots")
    reg_snaps = sorted(f for f in os.listdir(snap_dir) if f.startswith("registrations-")) if os.path.isdir(snap_dir) else []
    prev_sig, prev_date = None, None
    if len(reg_snaps) >= 2:
        prev = load_json(os.path.join(snap_dir, reg_snaps[-2]), {}) or {}
        prev_sig, prev_date = prev.get("signatures", {}), prev.get("date", "")
    policy_items = pol.get("items", [])

    for w in range(WEEK_COUNT):
        start = monday - dt.timedelta(days=7 * w)
        end = start + dt.timedelta(days=6)
        s, e = start.isoformat(), end.isoformat()
        new_recs = [r for r in records if s <= (r.get("permit_date") or "") <= e]
        published = [i for i in policy_items
                     if s <= (i.get("period_start") or "") <= e
                     and (i["kind"] != "법령해석례" or any(k in i["title"] for k in KEY))]
        modified = []
        if prev_sig is not None:
            cur_path = os.path.join(snap_dir, reg_snaps[-1])
            cur = (load_json(cur_path, {}) or {}).get("signatures", {})
            for rid, sig in cur.items():
                if rid in prev_sig and prev_sig[rid] != sig:
                    rec = next((r for r in records if str(r["id"]) == rid), None)
                    if rec:
                        modified.append({"name": rec["name"], "type": rec["type"],
                                         "district": f'{rec["sido"]} {rec["sigungu"]}',
                                         "before": prev_sig[rid].split("|")[1],
                                         "after": rec["status"]})
        weeks.append({
            "start": s, "end": e, "label": f"{s} – {e}",
            "counts": {
                "new": len(new_recs),
                "modified": len(modified),
                "published": len(published),
            },
            "new": [{"name": r["name"], "type": r["type"],
                     "district": f'{r["sido"]} {r["sigungu"]}', "date": r["permit_date"]}
                    for r in sorted(new_recs, key=lambda x: x["permit_date"], reverse=True)],
            "modified": modified,
            "published": [{"title": i["title"], "org": i["org"], "kind": i["kind"],
                           "status": i["status"], "date": i.get("period_start", ""),
                           "url": i.get("url", "")} for i in published],
        })

    weekly = {
        "meta": {
            "base_date": base_date,
            "previous_snapshot": prev_date,
            "has_baseline": prev_sig is not None,
            "note": ("이전 주 마감 스냅샷이 없어 이번 주 수집분이 비교 기준이 됩니다."
                     if prev_sig is None else
                     f"이전 스냅샷({prev_date}) 대비 변경분을 반영합니다."),
        },
        "weeks": weeks,
    }
    save_json(os.path.join(DATA, "weekly.json"), weekly)
    print(f"weekly.json  {os.path.getsize(os.path.join(DATA, 'weekly.json'))/1024:.0f} KB")

    # ---------------- 제도 자료실용 정규화
    SIDO = ["서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시",
            "울산광역시", "세종특별자치시", "경기도", "강원특별자치도", "충청북도", "충청남도",
            "전북특별자치도", "전남광주통합특별시", "전라남도", "경상북도", "경상남도",
            "제주특별자치도"]
    relevant = [i for i in policy_items
                if i["kind"] != "법령해석례" or any(k in i["title"] for k in KEY)]
    fields = []
    for it in relevant:
        kind = it["kind"]
        org = it.get("org", "")
        region = "전국"
        if kind == "자치법규":
            region = next((s for s in SIDO if org.startswith(s)), "전국")
        if kind == "자치법규":
            fld = "자치법규"
        elif kind == "법령해석례":
            fld = "인허가"
        elif kind == "현행 법령":
            fld = "법령"
        else:
            blob = it["title"] + org
            if "위생" in blob:
                fld = "위생"
            elif "농어촌" in blob:
                fld = "농어촌"
            else:
                fld = "관광"
        ps, pe = it.get("period_start", ""), it.get("period_end", "")
        if ps and pe:
            label = f"{ps.replace('-', '.')} ~ {pe.replace('-', '.')}"
        elif ps:
            label = ps.replace("-", ".")
        else:
            label = "-"
        fields.append({
            "id": it["id"], "kind": kind, "title": it["title"], "org": org,
            "region": region, "field": fld, "status": it.get("status", ""),
            "types": it.get("types", []), "impacts": it.get("impacts", []),
            "period_start": ps, "period_end": pe, "period_label": label,
            "url": it.get("url", ""), "reason": it.get("reason", ""),
            "summary": it.get("summary", ""), "question": it.get("question", ""),
            "answer": it.get("answer", ""), "dept": it.get("dept", ""),
            "law_type": it.get("law_type", ""), "revision": it.get("revision", ""),
            "requirement_text": it.get("requirement_text", ""),
            "impact_text": it.get("impact_text", ""),
        })
    fields.sort(key=lambda x: (x["period_start"] or "", x["title"]), reverse=True)
    save_json(os.path.join(DATA, "policy-items.json"),
              {"meta": pol.get("meta", {}), "items": fields})
    print(f"policy-items.json  {os.path.getsize(os.path.join(DATA, 'policy-items.json'))/1024:.0f} KB")


if __name__ == "__main__":
    build()
