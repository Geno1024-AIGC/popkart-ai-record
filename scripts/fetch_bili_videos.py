#!/usr/bin/env python3
"""
Slow, browser-like collector for Bilibili UP upload pages.

Why this exists:
- Bilibili space APIs are rate-limited and often require WBI signing.
- Instead of calling the API directly, we open the real upload page in a
  headless browser and capture the JSON responses the page itself requests.

Usage:
  python3 -m venv .venv
  . .venv/bin/activate
  pip install playwright
  playwright install chromium
  python scripts/fetch_bili_videos.py --uids 217098121 5097671 384003045 452128900

Output:
  data/raw/bili-<uid>.json

Notes:
- This script is intentionally VERY slow (random delays) to reduce load/risk.
- Run locally/manually. Do NOT run in CI on a schedule.
- Keep your own cookies private; do not commit them.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
except Exception as e:  # pragma: no cover
    print("[error] playwright is not installed.")
    print("Install with: pip install playwright && playwright install chromium")
    print(f"detail: {e}")
    sys.exit(2)


SEARCH_KEYWORDS = [
    "arc/search",
    "/x/space/wbi/arc/search",
    "/x/space/arc/search",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sleep_jitter(min_s: float, max_s: float, reason: str) -> None:
    sec = random.uniform(min_s, max_s)
    print(f"[sleep] {reason}: {sec:.1f}s")
    time.sleep(sec)


def is_search_response(url: str) -> bool:
    return any(k in url for k in SEARCH_KEYWORDS)


def safe_int(value: str, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return default


@dataclass
class VideoItem:
    bvid: str | None
    aid: int | None
    title: str
    description: str
    created: int | None
    created_at: str | None
    length: str | None
    play: int | None
    pic: str | None
    url: str | None


def normalize_video(v: dict[str, Any]) -> VideoItem:
    created = v.get("created")
    created_at = None
    if isinstance(created, (int, float)) and created > 0:
        try:
            created_at = datetime.fromtimestamp(int(created), tz=timezone.utc).astimezone().isoformat(timespec="seconds")
        except Exception:
            created_at = None
    bvid = v.get("bvid")
    url = f"https://www.bilibili.com/video/{bvid}/" if bvid else None
    return VideoItem(
        bvid=bvid,
        aid=v.get("aid"),
        title=str(v.get("title") or ""),
        description=str(v.get("description") or ""),
        created=int(created) if isinstance(created, (int, float)) else None,
        created_at=created_at,
        length=v.get("length"),
        play=v.get("play"),
        pic=v.get("pic"),
        url=url,
    )


def extract_videos_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    # Expected shape: { code, data: { list: { vlist: [...] } } }
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    lst = data.get("list")
    if not isinstance(lst, dict):
        return []
    vlist = lst.get("vlist")
    if not isinstance(vlist, list):
        return []
    return [v for v in vlist if isinstance(v, dict)]


def pick_name_from_payload(payload: dict[str, Any], fallback: str) -> str:
    data = payload.get("data")
    if isinstance(data, dict):
        # Sometimes page info is elsewhere; arc/search doesn't include name.
        # Keep fallback (UID) unless caller sets a better name.
        _ = data
    return fallback


def collect_one_uid(page: Any, uid: str, max_pages: int, page_delay: tuple[float, float]) -> dict[str, Any]:
    url = f"https://space.bilibili.com/{uid}/upload/video"
    print(f"[uid {uid}] opening {url}")

    captured: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    def on_response(resp: Any) -> None:
        try:
            rurl = resp.url
            if not is_search_response(rurl):
                return
            if resp.status != 200:
                print(f"[uid {uid}] non-200 search response: {resp.status} {rurl}")
                return
            # Some responses may not be JSON; guard.
            ct = (resp.headers or {}).get("content-type", "")
            if "json" not in ct and "text" not in ct:
                return
            payload = resp.json()
        except Exception:
            return
        if not isinstance(payload, dict):
            return
        vlist = extract_videos_from_payload(payload)
        if not vlist:
            # keep payload metadata for debugging, but don't spam
            captured.append({"_meta_only": True, "url": resp.url, "code": payload.get("code")})
            return
        added = 0
        for v in vlist:
            key = str(v.get("bvid") or v.get("aid") or v.get("title") or "")
            if not key or key in seen_keys:
                continue
            seen_keys.add(key)
            captured.append(v)
            added += 1
        print(f"[uid {uid}] captured {added} videos (total unique: {len(seen_keys)}) from {resp.url}")

    page.on("response", on_response)

    # Go to page slowly.
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    sleep_jitter(4.0, 8.0, "let page settle")

    # Gentle human-like warmup.
    for _ in range(random.randint(2, 4)):
        page.mouse.wheel(0, random.randint(300, 900))
        sleep_jitter(1.2, 3.0, "scroll")

    # Try to click "next page" a few times if present. Bilibili's pager structure
    # changes; we use a few tolerant selectors and stop if nothing happens.
    for page_no in range(1, max_pages + 1):
        print(f"[uid {uid}] page pass {page_no}/{max_pages}")
        sleep_jitter(page_delay[0], page_delay[1], "wait before next page action")

        # Scroll a bit to trigger lazy loads
        page.mouse.wheel(0, random.randint(400, 1200))
        sleep_jitter(1.0, 2.5, "scroll")

        if page_no >= max_pages:
            break

        # Attempt to find a "next" control.
        clicked = False
        candidates = [
            "button:has-text('下一页')",
            "a:has-text('下一页')",
            ".be-pager-next",
            ".vui_pagenation--btn-side:has-text('下一页')",
            "text=下一页",
        ]
        for sel in candidates:
            try:
                loc = page.locator(sel)
                if loc.count() > 0 and loc.first.is_visible():
                    loc.first.click(timeout=3000)
                    clicked = True
                    print(f"[uid {uid}] clicked next via selector: {sel}")
                    break
            except Exception:
                continue

        if not clicked:
            # Try clicking page number (page_no+1)
            try:
                loc = page.locator(f"text={page_no + 1}")
                if loc.count() > 0 and loc.first.is_visible():
                    loc.first.click(timeout=3000)
                    clicked = True
                    print(f"[uid {uid}] clicked page number {page_no + 1}")
            except Exception:
                clicked = False

        if not clicked:
            print(f"[uid {uid}] no next-page control found; stopping pagination")
            break

        # wait for network / render
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except PlaywrightTimeoutError:
            pass
        sleep_jitter(2.0, 5.0, "after pagination")

    # Filter out meta-only markers
    videos_raw = [v for v in captured if isinstance(v, dict) and not v.get("_meta_only")]
    videos = [asdict(normalize_video(v)) for v in videos_raw]

    # Deduplicate by bvid/aid/title while preserving order
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for v in videos:
        key = str(v.get("bvid") or v.get("aid") or v.get("title") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(v)

    return {
        "uid": uid,
        "space_url": url,
        "fetched_at": now_iso(),
        "count": len(out),
        "videos": out,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Slowly collect Bilibili UP videos via headless browser (captures page JSON).")
    ap.add_argument("--uids", nargs="+", required=True, help="Bilibili UIDs to fetch")
    ap.add_argument("--max-pages", type=int, default=2, help="Max upload pages to try per UID (default: 2)")
    ap.add_argument("--out-dir", default="data/raw", help="Output directory (default: data/raw)")
    ap.add_argument("--headful", action="store_true", help="Run with visible browser (default: headless)")
    ap.add_argument("--min-uid-delay", type=float, default=60.0, help="Min seconds to sleep between UIDs (default: 60)")
    ap.add_argument("--max-uid-delay", type=float, default=180.0, help="Max seconds to sleep between UIDs (default: 180)")
    ap.add_argument("--min-page-delay", type=float, default=5.0, help="Min seconds before page action (default: 5)")
    ap.add_argument("--max-page-delay", type=float, default=15.0, help="Max seconds before page action (default: 15)")
    ap.add_argument("--user-data-dir", default="", help="Optional persistent browser profile dir (keeps cookies locally)")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    uids = [str(u).strip() for u in args.uids if str(u).strip()]
    if not uids:
        print("[error] no uids")
        return 2

    print(f"[start] uids={uids} max_pages={args.max_pages} headful={args.headful}")
    print("[warn] This script is intentionally slow. Do not run it frequently.")

    with sync_playwright() as p:
        browser = None
        context = None
        if args.user_data_dir:
            context = p.chromium.launch_persistent_context(
                user_data_dir=args.user_data_dir,
                headless=not args.headful,
                locale="zh-CN",
                viewport={"width": 1366, "height": 900},
                user_agent=(
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            )
        else:
            browser = p.chromium.launch(headless=not args.headful)
            context = browser.new_context(
                locale="zh-CN",
                viewport={"width": 1366, "height": 900},
                user_agent=(
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            )

        context.set_default_timeout(30000)
        page = context.new_page()

        for i, uid in enumerate(uids):
            try:
                result = collect_one_uid(
                    page=page,
                    uid=uid,
                    max_pages=max(1, args.max_pages),
                    page_delay=(args.min_page_delay, args.max_page_delay),
                )
            except Exception as e:
                print(f"[uid {uid}] failed: {e}")
                result = {
                    "uid": uid,
                    "space_url": f"https://space.bilibili.com/{uid}/upload/video",
                    "fetched_at": now_iso(),
                    "count": 0,
                    "videos": [],
                    "error": str(e),
                }

            out_path = out_dir / f"bili-{uid}.json"
            out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"[uid {uid}] wrote {out_path} ({result.get('count', 0)} videos)")

            if i < len(uids) - 1:
                sleep_jitter(args.min_uid_delay, args.max_uid_delay, "between UIDs")

        context.close()
        if browser:
            browser.close()

    print("[done]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
