#!/usr/bin/env python3
"""관광숙박업(호스텔업·한옥체험업·외국인관광도시민박업) 제도 동향 수집기.

수집 출처 (모두 공식 공개 화면)
  1) 입법예고   국민참여입법센터  https://opinion.lawmaking.go.kr/gcom/ogLmPp
  2) 법령해석례 국가법령정보센터  https://www.law.go.kr/LSW/expcSc.do
  3) 자치법규   국가법령정보센터  https://www.law.go.kr/LSW/ordinSc.do
  4) 현행 법령  국가법령정보센터  https://www.law.go.kr/법령/<법령명>

결과: data/policies.json (+ 주간 비교용 data/snapshots/policies-<날짜>.json)

사용
  python3 scripts/fetch_policy.py                 # 전체 수집
  python3 scripts/fetch_policy.py --only notices  # 단계별 실행 (notices|interps|ords|laws)
  python3 scripts/fetch_policy.py --merge         # 저장된 단계 결과를 합쳐 policies.json 생성
"""
import argparse
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (clean, http_get, load_json, now_kst, save_json,  # noqa: E402
                    strip_tags, today_kst)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
PARTS = os.path.join(DATA, "_policy_parts")

OG_BASE = "https://opinion.lawmaking.go.kr"
OG_LIST = OG_BASE + "/gcom/ogLmPp"
EXP_LIST = "https://www.law.go.kr/LSW/expcSc.do"
EXP_DETAIL = "https://www.law.go.kr/LSW/expcInfoP.do"
ORD_LIST = "https://www.law.go.kr/LSW/ordinSc.do"

OG_QUERIES = ["관광진흥법", "공중위생관리법", "농어촌정비법"]
EXP_QUERIES = ["호스텔", "한옥체험", "도시민박", "관광숙박", "숙박업"]
ORD_QUERIES = ["한옥체험", "도시민박", "관광숙박"]

CURRENT_LAWS = [
    ("관광진흥법", "호스텔업·한옥체험업·외국인관광도시민박업 등록 근거"),
    ("관광진흥법 시행령", "관광숙박업 등록기준(별표 1)"),
    ("관광진흥법 시행규칙", "등록신청 서류·절차"),
    ("공중위생관리법", "숙박업 위생관리 기준"),
    ("농어촌정비법", "농어촌민박업 (비교 기준)"),
]

TYPE_KEYWORDS = [
    ("호스텔업", ["호스텔"]),
    ("한옥체험업", ["한옥"]),
    ("외국인관광도시민박업", ["도시민박", "외도민", "외국인관광"]),
]
IMPACT_RULES = [
    ("제재·처분", ["사업정지", "등록취소", "과태료", "벌칙", "처분"]),
    ("신규의무", ["의무를 부과", "이수", "금지"]),
    ("등록기준", ["등록기준", "등록 기준", "시설기준", "시설 기준"]),
    ("절차·서류", ["신청", "서류", "승인"]),
]


def tags(text, rules):
    return [name for name, kws in rules if any(k in text for k in kws)]


def parse_ymd(s):
    m = re.search(r"(\d{4})[.\-]\s*(\d{1,2})[.\-]\s*(\d{1,2})", s or "")
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""


def pmap(fn, seq, workers=4):
    out = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(fn, seq):
            out.append(res)
    return out


# ---------------------------------------------------------------- 입법예고
def og_index():
    found = {}
    for q in OG_QUERIES:
        try:
            html = http_get(OG_LIST, {"lsNm": q, "finishIncludeYn": "Y"})
        except Exception as exc:  # noqa: BLE001
            print(f"  ! {q}: {exc}")
            continue
        for tr in re.findall(r"<tr>(.*?)</tr>", html, re.S):
            m = re.search(r'href="/gcom/ogLmPp/(\d+)[^"]*"[^>]*title="([^"]*)"', tr)
            if not m:
                continue
            oid, title = m.group(1), clean(m.group(2))
            if oid in found:
                continue
            tds = re.findall(r'<td[^>]*data-th="([^"]*)"[^>]*>(.*?)</td>', tr, re.S)
            d = {k: clean(strip_tags(v)) for k, v in tds}
            period = d.get("입법의견 접수기간", "")
            dates = re.findall(r"\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.", period)
            org_cell = re.sub(r"\s+", " ", strip_tags(d.get("소관부처 (법령종류)", "")))
            om = re.match(r"(.+?)\s*\((.*?)\)", org_cell)
            found[oid] = {
                "id": "notice-" + oid,
                "kind": "입법예고",
                "title": title,
                "org": clean(om.group(1)) if om else org_cell,
                "law_type": clean(om.group(2)) if om else "",
                "field": (d.get("법령분야 (주요적용대상)", "").split() or [""])[0],
                "period_start": parse_ymd(dates[0]) if dates else "",
                "period_end": parse_ymd(dates[1]) if len(dates) > 1 else "",
                "dday_text": d.get("입법의견 남은기간", ""),
                "comments": d.get("의견수", ""),
                "url": f"{OG_BASE}/gcom/ogLmPp/{oid}",
            }
        time.sleep(0.2)
    return found


def og_detail(item):
    text = ""
    try:
        text = strip_tags(http_get(item["url"]))
    except Exception as exc:  # noqa: BLE001
        print(f"  ! 상세 실패 {item['id']}: {exc}")
    i1, i2, i3 = (text.find("1. 개정이유"), text.find("2. 주요내용"), text.find("3. 의견제출"))
    reason = clean(text[i1 + len("1. 개정이유"):i2]) if i1 >= 0 and i2 > i1 else ""
    summary = clean(text[i2 + len("2. 주요내용"):i3]) if i2 >= 0 and i3 > i2 else ""
    dm = re.search(r"소관부처[^\n]*\n?\s*(.+?)\s*\(\s*\n?\s*(.+?)\s*\)", text)
    blob = f"{item['title']} {reason} {summary}"
    item = dict(item)
    item.update({
        "reason": reason[:1500],
        "summary": summary[:1800],
        "dept": clean(dm.group(2)) if dm else "",
        "types": tags(blob, TYPE_KEYWORDS) or (["숙박업 전체"] if "숙박" in blob else []),
        "impacts": tags(blob, IMPACT_RULES),
        "status": "진행중" if re.search(r"잔여일", text) and "만료" not in item.get("dday_text", "") else "마감",
        "requirement_text": (reason or summary)[:500],
        "impact_text": (summary or reason)[:500],
        "detail_ok": bool(reason or summary),
    })
    return item


def collect_notices():
    print("[입법예고] 국민참여입법센터")
    idx = og_index()
    print(f"  목록 {len(idx)}건 → 상세 수집")
    items = pmap(og_detail, list(idx.values()), workers=4)
    items.sort(key=lambda x: (x["period_start"], x["title"]), reverse=True)
    print(f"  완료 {len(items)}건 (본문 확보 {sum(1 for i in items if i['detail_ok'])}건)")
    return items


# ---------------------------------------------------------------- 법령해석례
def exp_index():
    found = {}
    for q in EXP_QUERIES:
        try:
            html = http_get(EXP_LIST, {"menuId": "7", "subMenuId": "51", "tabMenuId": "237",
                                       "query": q, "outmax": "150"})
        except Exception as exc:  # noqa: BLE001
            print(f"  ! {q}: {exc}")
            continue
        for tr in re.findall(r"<tr>(.*?)</tr>", html, re.S):
            m = re.search(r"expcView\('(\d+)'", tr)
            if not m:
                continue
            seq = m.group(1)
            if seq in found:
                continue
            tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
            if len(tds) < 5:
                continue
            found[seq] = {
                "id": "interp-" + seq,
                "kind": "법령해석례",
                "title": clean(strip_tags(tds[1])),
                "case_no": clean(strip_tags(tds[2])),
                "date": parse_ymd(clean(strip_tags(tds[3]))),
                "org": clean(strip_tags(tds[4])),
                "url": f"{EXP_DETAIL}?expcSeq={seq}&menuId=7&subMenuId=51&tabMenuId=237&tabMenuIdx=1&listShowYn=Y",
                "field": "인허가",
            }
        time.sleep(0.2)
    return found


def exp_detail(item):
    text = ""
    try:
        text = strip_tags(http_get(item["url"]))
    except Exception as exc:  # noqa: BLE001
        print(f"  ! 상세 실패 {item['id']}: {exc}")
    q1, a1, r1 = text.find("【질의요지】"), text.find("【회답】"), text.find("【이유】")
    question = clean(text[q1 + 6:a1]) if q1 >= 0 and a1 > q1 else ""
    answer = clean(text[a1 + 4:(r1 if r1 > a1 else len(text))]) if a1 >= 0 else ""
    blob = f"{item['title']} {question} {answer}"
    item = dict(item)
    item.update({
        "question": question[:1400],
        "answer": answer[:1600],
        "types": tags(blob, TYPE_KEYWORDS) or (["숙박업 전체"] if "숙박" in blob else []),
        "impacts": tags(blob, IMPACT_RULES) or ["해석·적용"],
        "status": "해석례",
        "period_start": item["date"],
        "period_end": "",
        "requirement_text": question[:500],
        "impact_text": answer[:500],
        "detail_ok": bool(question or answer),
    })
    return item


def collect_interpretations():
    print("[법령해석례] 국가법령정보센터")
    idx = exp_index()
    print(f"  목록 {len(idx)}건 → 상세 수집")
    items = pmap(exp_detail, list(idx.values()), workers=4)
    items.sort(key=lambda x: x["date"], reverse=True)
    print(f"  완료 {len(items)}건 (본문 확보 {sum(1 for i in items if i['detail_ok'])}건)")
    return items


# ---------------------------------------------------------------- 자치법규
def collect_ordinances():
    print("[자치법규] 국가법령정보센터")
    found = {}
    for q in ORD_QUERIES:
        try:
            html = http_get(ORD_LIST, {"menuId": "3", "subMenuId": "35", "tabMenuId": "163",
                                       "query": q, "outmax": "100"})
        except Exception as exc:  # noqa: BLE001
            print(f"  ! {q}: {exc}")
            continue
        for tr in re.findall(r"<tr>(.*?)</tr>", html, re.S):
            m = re.search(r"ordinInfPop\('(\d+)'[^)]*\)[^>]*>(.*?)</a>", tr, re.S)
            if not m:
                continue
            seq, title = m.group(1), clean(strip_tags(m.group(2)))
            if seq in found:
                continue
            tds = [clean(strip_tags(x)) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            found[seq] = {
                "id": "ordin-" + seq,
                "kind": "자치법규",
                "title": title,
                "org": tds[1] if len(tds) > 1 else "",
                "law_type": tds[3] if len(tds) > 3 else "",
                "promulgation_no": tds[4] if len(tds) > 4 else "",
                "period_start": parse_ymd(tds[5]) if len(tds) > 5 else "",
                "period_end": "",
                "revision": tds[6] if len(tds) > 6 else "",
                "url": (f"https://www.law.go.kr/LSW/ordinInfoP.do?ordinSeq={seq}&gubun=ELIS"
                        "&conDatGubunCd=0&menuId=3&subMenuId=35&tabMenuId=163&section=ordinNm&listShowYn=Y"),
                "field": "자치법규",
            }
        time.sleep(0.2)
    for item in found.values():
        blob = item["title"]
        item.update({
            "status": "공포",
            "types": tags(blob, TYPE_KEYWORDS) or ["숙박업 전체"],
            "impacts": ["자치법규"],
            "requirement_text": f'{item["org"]} {item["law_type"]} · {item["revision"]}'.strip(),
            "impact_text": "지자체 조례·규칙의 제정·개정 사항으로, 해당 지자체의 숙박업 인허가·운영 기준에 반영됩니다.",
            "detail_ok": True,
        })
    items = sorted(found.values(), key=lambda x: x["period_start"], reverse=True)
    print(f"  완료 {len(items)}건")
    return items


def collect_laws():
    print("[현행 법령] 링크 목록")
    out = []
    for name, desc in CURRENT_LAWS:
        out.append({
            "id": "law-" + name.replace(" ", ""),
            "kind": "현행 법령",
            "title": name,
            "org": "법제처",
            "field": "인허가",
            "status": "시행중",
            "types": tags(name + desc, TYPE_KEYWORDS) or ["숙박업 전체"],
            "impacts": ["기준법령"],
            "period_start": "",
            "period_end": "",
            "url": "https://www.law.go.kr/법령/" + name.replace(" ", ""),
            "requirement_text": desc,
            "impact_text": "현행 기준 법령입니다. 조문·별표에서 등록기준과 시설·위생 요건을 확인할 수 있습니다.",
            "detail_ok": True,
        })
    return out


def merge():
    parts = {}
    for name in ("notices", "interps", "ords", "laws"):
        parts[name] = load_json(os.path.join(PARTS, name + ".json"), []) or []
    items = parts["notices"] + parts["interps"] + parts["ords"] + parts["laws"]
    items.sort(key=lambda x: (x.get("period_start") or "", x["title"]), reverse=True)
    out = {
        "meta": {
            "collected_at": now_kst(),
            "base_date": today_kst(),
            "sources": {
                "입법예고": OG_LIST,
                "법령해석례": EXP_LIST,
                "자치법규": ORD_LIST,
                "현행 법령": "https://www.law.go.kr/법령/",
            },
            "counts": {k: len(v) for k, v in
                       (("입법예고", parts["notices"]), ("법령해석례", parts["interps"]),
                        ("자치법규", parts["ords"]), ("현행 법령", parts["laws"]))},
        },
        "items": items,
    }
    save_json(os.path.join(DATA, "policies.json"), out)
    print(f"저장 완료 → data/policies.json ({len(items)}건)")
    snap = {"date": today_kst(), "collected_at": out["meta"]["collected_at"],
            "items": [{"id": i["id"], "title": i["title"], "status": i["status"],
                       "period_start": i.get("period_start", ""), "period_end": i.get("period_end", "")}
                      for i in items]}
    save_json(os.path.join(DATA, "snapshots", f"policies-{today_kst()}.json"), snap)
    print(f"스냅샷 → data/snapshots/policies-{today_kst()}.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["notices", "interps", "ords", "laws"])
    ap.add_argument("--merge", action="store_true")
    args = ap.parse_args()
    os.makedirs(PARTS, exist_ok=True)
    os.makedirs(os.path.join(DATA, "snapshots"), exist_ok=True)

    if args.merge:
        merge()
        return
    stage = args.only
    if stage in (None, "notices"):
        save_json(os.path.join(PARTS, "notices.json"), collect_notices())
    if stage in (None, "interps"):
        save_json(os.path.join(PARTS, "interps.json"), collect_interpretations())
    if stage in (None, "ords"):
        save_json(os.path.join(PARTS, "ords.json"), collect_ordinances())
    if stage in (None, "laws"):
        save_json(os.path.join(PARTS, "laws.json"), collect_laws())
    if stage is None:
        merge()


if __name__ == "__main__":
    main()
