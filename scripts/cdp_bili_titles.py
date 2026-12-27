#!/usr/bin/env python3
"""
Fetch a Bilibili UP's video titles through Chrome DevTools Protocol (CDP).

Why CDP:
- Direct API calls from plain requests/urllib are easily blocked (412 / -799).
- Here we launch a real headless Chromium (or attach to an existing browser),
  open a Bilibili page and run fetches *inside the page* via Runtime.evaluate,
  reusing the browser's cookies, TLS fingerprint and same-site context.

Usage:
  # Launch headless Chromium automatically
  python3 scripts/cdp_bili_titles.py --uid 2503223 --max-pages 2
  python3 scripts/cdp_bili_titles.py --uid 2503223 --parse

  # Attach to your own Chrome started with --remote-debugging-port=9222
  # (recommended if your IP is blocked or you are logged in)
  python3 scripts/cdp_bili_titles.py --uid 2503223 --cdp-port 9222

Output:
  data/raw/bili-<uid>.json (same layout as scripts/fetch_bili_videos.py)

Notes:
- Requires a local Chromium/Chrome binary (auto-detected).
- Default pacing is deliberately slow; keep --max-pages small and run manually.
- No third-party Python packages are needed (stdlib-only minimal CDP client).
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import random
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

CHROME_CANDIDATES = [
    "chromium-browser",
    "chromium",
    "google-chrome",
    "google-chrome-stable",
    "chrome",
    "/snap/bin/chromium",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------------------
# Minimal WebSocket client (RFC 6455, text frames only; enough for CDP)
# ---------------------------------------------------------------------------


class WebSocket:
    def __init__(self, url: str, timeout: float = 20.0):
        if not url.startswith("ws://"):
            raise ValueError(f"only ws:// supported, got {url}")
        hostport, path = url[5:].split("/", 1)
        path = "/" + path
        host, port_s = hostport.split(":")
        self.sock = socket.create_connection((host, int(port_s)), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {hostport}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("websocket handshake failed")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        if b"101" not in head.split(b"\r\n")[0]:
            raise ConnectionError(f"websocket handshake rejected: {head[:200]!r}")
        self._buf = rest

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("websocket closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        header = bytearray([0x80 | opcode])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def send_json(self, obj: Any) -> None:
        self._send_frame(0x1, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def recv_json(self) -> Any:
        chunks: list[bytes] = []
        while True:
            b0, b1 = self._recv_exact(2)
            fin = b0 & 0x80
            opcode = b0 & 0x0F
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if (b1 & 0x80) else None
            payload = self._recv_exact(length)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if opcode == 0x8:
                raise EOFError("websocket closed by peer")
            if opcode == 0x9:  # ping -> pong
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            chunks.append(payload)
            if fin:
                return json.loads(b"".join(chunks).decode("utf-8", "ignore"))

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# CDP helpers
# ---------------------------------------------------------------------------


class CDP:
    def __init__(self, ws_url: str):
        self.ws = WebSocket(ws_url)
        self._id = 0

    def call(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        self._id += 1
        my_id = self._id
        self.ws.sock.settimeout(timeout)
        self.ws.send_json({"id": my_id, "method": method, "params": params or {}})
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                msg = self.ws.recv_json()
            except socket.timeout:
                continue
            if msg.get("id") == my_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} failed: {msg['error']}")
                return msg
        raise TimeoutError(f"CDP {method} timed out")

    def evaluate(self, expression: str, timeout: float = 40.0):
        res = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "awaitPromise": True,
                "returnByValue": True,
                "timeout": int(timeout * 1000),
            },
            timeout=timeout + 5,
        )
        result = res.get("result", {})
        if "exceptionDetails" in result:
            detail = result["exceptionDetails"]
            text = (detail.get("exception") or {}).get("description") or detail.get("text")
            raise RuntimeError(f"JS exception: {text}")
        return (result.get("result") or {}).get("value")

    def wait_ready(self, seconds: float = 10.0) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            try:
                if self.evaluate("document.readyState", timeout=3) == "complete":
                    return
            except Exception:
                pass
            time.sleep(0.4)


def http_json(port: int, path: str, method: str = "GET", timeout: float = 5.0):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else {}


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_chrome(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    for name in CHROME_CANDIDATES:
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit("no chromium/chrome binary found; pass --chrome /path/to/chrome")


def launch_chrome(port: int, profile_dir: str, headless: bool, chrome: str) -> subprocess.Popen:
    args = [
        chrome,
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--disable-background-networking",
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1280,900",
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
    ]
    if headless:
        args.append("--headless=new")
    args.append("about:blank")
    proc = subprocess.Popen(
        args,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.time() + 20
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit("chromium exited early; try --chrome or --cdp-port")
        try:
            http_json(port, "/json/version", timeout=1)
            return proc
        except Exception:
            time.sleep(0.3)
    raise SystemExit("timed out waiting for chromium DevTools endpoint")


def open_tab(port: int) -> CDP:
    # PUT /json/new is required by newer Chromium versions.
    for method in ("PUT", "GET"):
        try:
            target = http_json(port, "/json/new?about:blank", method=method)
            return CDP(target["webSocketDebuggerUrl"])
        except Exception:
            continue
    raise SystemExit("failed to open a new tab via CDP")


def attach_port(args: argparse.Namespace) -> tuple[int, subprocess.Popen | None, str | None]:
    if args.cdp_port:
        return args.cdp_port, None, None
    port = find_free_port()
    profile = args.user_data_dir
    if profile:
        Path(profile).mkdir(parents=True, exist_ok=True)
        cleanup = None
    else:
        cleanup = tempfile.mkdtemp(prefix="cdp-bili-")
        profile = cleanup
    chrome = find_chrome(args.chrome)
    log(f"[cdp] launching {chrome} on port {port} (profile={profile})")
    proc = launch_chrome(port, profile, headless=not args.headful, chrome=chrome)
    return port, proc, cleanup


# ---------------------------------------------------------------------------
# Bilibili extraction (runs in the browser page)
# ---------------------------------------------------------------------------


def strip_html(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def to_date(ts: Any) -> str | None:
    try:
        n = int(ts)
        if n > 0:
            return datetime.fromtimestamp(n).strftime("%Y-%m-%d")
    except Exception:
        pass
    return None


def fetch_up_name(cdp: CDP, uid: str) -> str | None:
    expr = r"""
(async () => {
  try {
    const r = await fetch('https://api.bilibili.com/x/web-interface/card?mid=__UID__', {credentials:'include'});
    const j = await r.json();
    if (j && j.data && j.data.card && j.data.card.name) return String(j.data.card.name);
  } catch (e) {}
  const t = document.title || '';
  return t.split('的投稿视频')[0].split('的个人空间')[0].trim() || null;
})()
"""
    expr = expr.replace("__UID__", uid)
    try:
        name = cdp.evaluate(expr)
        return str(name).strip() if name else None
    except Exception:
        return None


def search_videos_page(
    cdp: CDP, keyword: str, page: int, order: str = "pubdate", page_size: int = 20
) -> dict:
    expr = r"""
(async () => {
  const qs = new URLSearchParams({
    search_type: 'video',
    keyword: __KEYWORD__,
    order: __ORDER__,
    page: String(__PAGE__),
    page_size: String(__SIZE__),
  });
  const r = await fetch('https://api.bilibili.com/x/web-interface/search/type?' + qs.toString(), {
    credentials: 'include',
    headers: {'Accept': 'application/json, text/plain, */*'},
  });
  const text = await r.text();
  let j;
  try { j = JSON.parse(text); } catch (e) {
    return {httpStatus: r.status, code: -1, message: 'non-json response', raw: text.slice(0, 200)};
  }
  const data = j.data || {};
  return {
    httpStatus: r.status,
    code: j.code,
    message: j.message,
    numResults: data.numResults,
    numPages: data.numPages,
    page: data.page,
    result: data.result || [],
  };
})()
"""
    expr = (
        expr.replace("__KEYWORD__", json.dumps(keyword))
        .replace("__ORDER__", json.dumps(order))
        .replace("__PAGE__", str(int(page)))
        .replace("__SIZE__", str(int(page_size)))
    )
    return cdp.evaluate(expr, timeout=45) or {}


def normalize_item(v: dict, uid: str, author: str | None) -> dict:
    title = strip_html(str(v.get("title") or ""))
    bvid = v.get("bvid")
    created = v.get("pubdate")
    url = f"https://www.bilibili.com/video/{bvid}/" if bvid else None
    return {
        "bvid": bvid,
        "aid": v.get("aid"),
        "title": title,
        "description": strip_html(str(v.get("description") or "")),
        "created": int(created) if isinstance(created, (int, float)) else None,
        "created_at": to_date(created),
        "publishedAt": to_date(created),
        "length": v.get("duration") or v.get("length"),
        "play": v.get("play"),
        "pic": v.get("pic"),
        "url": url,
        "author": v.get("author") or author,
        "authorUrl": f"https://space.bilibili.com/{uid}",
    }


def with_cdp(args: argparse.Namespace, fn):
    port, proc, cleanup = attach_port(args)
    cdp: CDP | None = None
    try:
        cdp = open_tab(port)
        cdp.call("Network.enable")
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        return fn(cdp)
    finally:
        if cdp:
            cdp.ws.close()
        if proc is not None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if cleanup and not args.keep_profile:
            shutil.rmtree(cleanup, ignore_errors=True)


def warmup(cdp: CDP, uid: str | None, args: argparse.Namespace) -> None:
    url = (
        f"https://space.bilibili.com/{uid}/upload/video"
        if uid
        else "https://www.bilibili.com/video/BV16D2LzjESa/"
    )
    log(f"[cdp] warming up on {url}")
    cdp.call("Page.navigate", {"url": url})
    cdp.wait_ready(15)
    if args.warmup:
        time.sleep(args.warmup)


def collect_one(
    cdp: CDP,
    uid: str,
    keyword: str | None,
    max_pages: int,
    delay: tuple[float, float],
    args: argparse.Namespace,
) -> dict:
    author = fetch_up_name(cdp, uid)
    log(f"[uid {uid}] author: {author or '(unknown)'}")

    # Prefer explicit keyword; otherwise search by UP name (and retry with a
    # game hint if the name search yields nothing). Results are always filtered by mid.
    keywords: list[str] = [keyword] if keyword else ([author, f"{author} 跑跑卡丁车"] if author else [])

    videos: list[dict] = []
    seen: set[str] = set()

    for kw in keywords:
        log(f"[uid {uid}] search keyword: {kw!r}")
        for page in range(1, max_pages + 1):
            log(f"[uid {uid}] page {page}/{max_pages}")
            try:
                payload = search_videos_page(cdp, kw, page, page_size=args.page_size)
            except Exception as exc:
                log(f"[uid {uid}] search failed: {exc}")
                break
            code = payload.get("code")
            if code != 0:
                log(f"[uid {uid}] search error: http={payload.get('httpStatus')} code={code} msg={payload.get('message')}")
                break
            result = payload.get("result") or []
            added = 0
            for item in result:
                if str(item.get("mid")) != str(uid):
                    continue
                key = str(item.get("bvid") or item.get("aid") or item.get("title") or "")
                if not key or key in seen:
                    continue
                seen.add(key)
                videos.append(normalize_item(item, uid, author))
                added += 1
            log(f"[uid {uid}] got {len(result)} results, {added} new from target UP (total {len(videos)})")
            num_pages = int(payload.get("numPages") or page)
            if not result or page >= max_pages or page >= num_pages:
                break
            delay_s = random.uniform(delay[0], delay[1])
            log(f"[uid {uid}] sleeping {delay_s:.1f}s")
            time.sleep(delay_s)
        if videos:
            break

    if not videos:
        log(f"[uid {uid}][warn] no videos matched (rate limit or login required?)")

    videos.sort(key=lambda v: v.get("created") or 0, reverse=True)
    return {
        "uid": uid,
        "author": author,
        "source": "bilibili-search-via-cdp",
        "space_url": f"https://space.bilibili.com/{uid}/upload/video",
        "fetched_at": now_iso(),
        "keyword": keywords,
        "count": len(videos),
        "videos": videos,
    }


def collect(uid: str, keyword: str | None, max_pages: int, delay: tuple[float, float], args: argparse.Namespace) -> dict:
    return with_cdp(args, lambda cdp: (warmup(cdp, uid, args), collect_one(cdp, uid, keyword, max_pages, delay, args))[1])


def collect_many(
    uids: list[str], max_pages: int, delay: tuple[float, float], args: argparse.Namespace
) -> list[dict]:
    def run(cdp: CDP) -> list[dict]:
        warmup(cdp, None, args)
        out: list[dict] = []
        for idx, uid in enumerate(uids, 1):
            log(f"[batch {idx}/{len(uids)}] uid={uid}")
            data = collect_one(cdp, uid, None, max_pages, delay, args)
            path = (ROOT / "data" / "raw" / f"bili-{uid}.json") if not args.out else Path(args.out) / f"bili-{uid}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            out.append(data)
            if idx < len(uids):
                gap = random.uniform(args.uid_delay_min, args.uid_delay_max)
                log(f"[batch] sleeping {gap:.1f}s before next UP")
                time.sleep(gap)
        return out

    return with_cdp(args, run)


def print_titles(data: dict, limit: int = 0) -> None:
    videos = data["videos"]
    if limit:
        videos = videos[:limit]
    for i, v in enumerate(videos, 1):
        date = v.get("publishedAt") or "????-??-??"
        log(f"{i:>2}. {date} {v.get('bvid')}  {v.get('title')}")


def parse_titles(data: dict) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import parse_title as pt

    clean = 0
    log("\n[parse] title -> candidate record")
    for v in data["videos"]:
        p = pt.parse_title(
            v.get("title") or "",
            video_url=v.get("url"),
            published_at=v.get("publishedAt"),
            author=v.get("author") or data.get("author"),
            author_url=v.get("authorUrl"),
        )
        if p.clean and p.record.get("record") and p.record.get("track"):
            clean += 1
        status = "OK" if p.clean else "REVIEW(" + ",".join(p.warnings) + ")"
        r = p.record
        log(
            f"  {status:<28} {r.get('track') or '?':<16} {r.get('record') or '?':<9} "
            f"{(r.get('kart') or '?'):<12} {(r.get('setup') or '-')}"
        )
        log(f"      {v.get('title')}")
    log(f"[parse] clean={clean}/{len(data['videos'])}")


def recorded_uids() -> list[str]:
    uids: list[str] = []

    def add(uid: str | None) -> None:
        if uid and str(uid).isdigit() and str(uid) not in uids:
            uids.append(str(uid))

    ups_path = ROOT / "data" / "ups.json"
    if ups_path.exists():
        for u in json.loads(ups_path.read_text(encoding="utf-8")).get("ups", []):
            add((u or {}).get("uid"))
    for name in ("records-all.json", "records.json", "cardboard.json"):
        path = ROOT / "data" / name
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for r in data.get("records", []):
            add((r.get("authorUrl") or "").rstrip("/").split("/")[-1])
    for path in sorted((ROOT / "data" / "raw").glob("bili-*.json")):
        add(path.stem.split("-", 1)[-1])
    return uids


def main() -> int:
    ap = argparse.ArgumentParser(description="CDP-based Bilibili UP video title collector")
    ap.add_argument("--uid", help="Single Bilibili UP UID (mid)")
    ap.add_argument("--uids", nargs="+", help="Collect multiple UIDs in one browser session")
    ap.add_argument("--all-recorded", action="store_true", help="Collect all UIDs present in the DB files or data/raw/")
    ap.add_argument("--keyword", help="Search keyword (single UID only; default: UP name, then UP name + 跑跑卡丁车)")
    ap.add_argument("--max-pages", type=int, default=2, help="Search pages per keyword (default 2)")
    ap.add_argument("--page-size", type=int, default=20)
    ap.add_argument("--min-delay", type=float, default=3.0)
    ap.add_argument("--max-delay", type=float, default=7.0)
    ap.add_argument("--uid-delay-min", type=float, default=6.0, help="Min pause between UIDs (batch mode)")
    ap.add_argument("--uid-delay-max", type=float, default=12.0, help="Max pause between UIDs (batch mode)")
    ap.add_argument("--warmup", type=float, default=5.0, help="Seconds to wait after opening warmup page")
    ap.add_argument("--cdp-port", type=int, help="Attach to an existing browser on this DevTools port")
    ap.add_argument("--headful", action="store_true", help="Show the browser window (if launching)")
    ap.add_argument("--chrome", help="Path to chromium/chrome binary")
    ap.add_argument("--user-data-dir", help="Persistent profile dir (e.g. .chrome-profile, do not commit)")
    ap.add_argument("--keep-profile", action="store_true")
    ap.add_argument("--out", help="Output JSON path (single UID) or directory (batch); default data/raw/")
    ap.add_argument("--parse", action="store_true", help="Run scripts/parse_title.py on collected titles")
    ap.add_argument("--limit-print", type=int, default=0, help="Limit printed titles per UP (0 = all)")
    args = ap.parse_args()

    uids: list[str] = []
    if args.uid:
        uids.append(args.uid)
    if args.uids:
        uids.extend(args.uids)
    if args.all_recorded:
        for uid in recorded_uids():
            if uid not in uids:
                uids.append(uid)
    if not uids:
        raise SystemExit("provide --uid, --uids ..., or --all-recorded")

    if len(uids) == 1 and not args.all_recorded:
        data = collect(uids[0], args.keyword, args.max_pages, (args.min_delay, args.max_delay), args)
        out = Path(args.out) if args.out else ROOT / "data" / "raw" / f"bili-{uids[0]}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log(f"[done] saved {len(data['videos'])} videos to {out}")
        if data["videos"]:
            print_titles(data, args.limit_print)
        else:
            log("[done] no videos collected")
        if args.parse:
            parse_titles(data)
        return 0 if data["videos"] else 1

    datasets = collect_many(uids, args.max_pages, (args.min_delay, args.max_delay), args)
    total = sum(len(d["videos"]) for d in datasets)
    ok = sum(1 for d in datasets if d["videos"])
    log(f"[done] batch finished: {ok}/{len(datasets)} UPs, {total} videos in total")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
