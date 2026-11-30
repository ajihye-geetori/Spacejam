"""공통 HTTP 유틸 (표준 라이브러리만 사용).

GitHub Actions 러너에서 별도 pip 설치 없이 동작하도록 requests 를 쓰지 않는다.
"""
import gzip
import io
import json
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15")

DEFAULT_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    "Connection": "close",
}


def build_url(url, params=None):
    if not params:
        return url
    clean = {k: v for k, v in params.items() if v is not None and v != ""}
    return url + ("&" if "?" in url else "?") + urllib.parse.urlencode(clean)


def http_get(url, params=None, headers=None, timeout=45, retries=3, sleep=0.6, referer=None):
    """HTML/JSON 텍스트를 가져온다. 실패 시 재시도 후 예외."""
    full = build_url(url, params)
    hdrs = dict(DEFAULT_HEADERS)
    if headers:
        hdrs.update(headers)
    if referer:
        hdrs["Referer"] = referer

    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(full, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                enc = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in enc:
                    raw = gzip.decompress(raw)
                elif "deflate" in enc:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                charset = resp.headers.get_content_charset() or "utf-8"
                try:
                    text = raw.decode(charset, errors="replace")
                except LookupError:
                    text = raw.decode("utf-8", errors="replace")
                return text
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                time.sleep(sleep * attempt + random.random() * 0.4)
    raise RuntimeError(f"GET 실패 {full} :: {last_err}")


def strip_tags(html):
    txt = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    txt = re.sub(r"<br\s*/?>", "\n", txt, flags=re.I)
    txt = re.sub(r"</(p|div|li|tr|h\d)>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = (txt.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
              .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'")
              .replace("&middot;", "·").replace("&rsquo;", "'").replace("&lsquo;", "'")
              .replace("&ldquo;", '"').replace("&rdquo;", '"'))
    txt = re.sub(r"&#(\d+);", lambda m: chr(int(m.group(1))), txt)
    txt = re.sub(r"[ \t\u00a0]+", " ", txt)
    txt = re.sub(r"\n\s*\n+", "\n", txt)
    return txt.strip()


def clean(text):
    if text is None:
        return ""
    return re.sub(r"\s+", " ", str(text)).strip()


def _kst_struct():
    """실행 환경 시간대와 무관하게 KST(UTC+9) 기준 시각."""
    return time.gmtime(time.time() + 9 * 3600)


def now_kst():
    """KST 현재 시각 ISO 문자열 (초 단위)."""
    return time.strftime("%Y-%m-%dT%H:%M:%S+09:00", _kst_struct())


def today_kst():
    return time.strftime("%Y-%m-%d", _kst_struct())


def save_json(path, obj, indent=None):
    import os
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))
        fh.write("\n")


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default
