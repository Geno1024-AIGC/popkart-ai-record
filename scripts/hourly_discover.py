#!/usr/bin/env python3
"""
Hourly whole-site discovery of new PopKart AI record videos on Bilibili.

Searches Bilibili by multiple keywords ordered by publish time, filters results
with the project's existing AI/record rules, adds clean hits to data/raw/bili-<uid>.json
(batch-collecting upload history for newly seen UPs), rebuilds the DB from raw,
and optionally commits/pushes the data update.

Examples:
  python3 scripts/hourly_discover.py                # dry-run audit, no writes
  python3 scripts/hourly_discover.py --write        # update raw + DB, no git push
  python3 scripts/hourly_discover.py --write --push # full unattended refresh
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import time
from argparse import Namespace
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cdp_bili_titles as cdp
import rebuild_db_from_raw as rb
import upsert_record as store

# Bilibili keyword search matches titles only, so include kart/track keywords
# to catch AI runs whose "AI" marker appears solely in the description.
DEFAULT_KEYWORDS = [
    "跑跑卡丁车 AI",
    "跑跑卡丁车AI",
    "跑跑卡丁车 AI 记录",
    "跑跑卡丁车 拟人",
    "跑跑卡丁车 纸箱车",
    "跑跑卡丁车 低音炮",
    "跑跑卡丁车 疾影",
    "跑跑卡丁车 高速公路",
    "跑跑卡丁车 计时赛",
    "跑跑卡丁车 合金E2",
]


def log(msg: str) -> None:
    print(msg, flush=True)


def known_bvs() -> set[str]:
    bvs = set(rb.EXCLUDE.keys())
    for path in [rb.store.ALL_PATH, *store.AUX_PATHS, store.BEST_PATH]:
        if not path.exists():
            continue
        for row in json.loads(path.read_text(encoding="utf-8")).get("records", []):
            bv = rb.bvid_of(row.get("videoUrl"))
            if bv:
                bvs.add(bv)
    return bvs


def fetch_video_tags(conn: cdp.CDP, bvid: str) -> list[str]:
    """Read Bilibili video tags (often declare AI when title/description do not)."""
    url = f"https://api.bilibili.com/x/tag/archive/tags?bvid={bvid}"
    expr = f"fetch({json.dumps(url)},{{credentials:'include'}}).then(r=>r.text())"
    try:
        payload = json.loads(conn.evaluate(expr) or "{}")
    except Exception:
        return []
    if payload.get("code") != 0:
        return []
    return [str(t.get("tag_name") or "") for t in (payload.get("data") or []) if t.get("tag_name")]


def discover(cdp_args: Namespace, keywords: list[str], max_pages: int,
             page_size: int, min_delay: float, max_delay: float,
             cutoff: int) -> list[dict]:
    """Search keywords by pubdate and return clean unseen AI record videos."""
    known = known_bvs()
    seen: set[str] = set()
    tracks, karts = rb.build_vocab()
    found: list[dict] = []
    tag_cache: dict[str, list[str]] = {}
    tag_checks = 0

    def run(conn: cdp.CDP) -> list[dict]:
        nonlocal tag_checks
        cdp.warmup(conn, None, cdp_args)
        for kw in keywords:
            log(f"[discover] keyword={kw!r}")
            for page in range(1, max_pages + 1):
                try:
                    payload = cdp.search_videos_page(conn, kw, page, order="pubdate", page_size=page_size)
                except Exception as exc:
                    log(f"[discover] search failed on {kw!r} page {page}: {exc}")
                    break
                code = payload.get("code")
                if code != 0:
                    log(f"[discover] search error http={payload.get('httpStatus')} code={code} msg={payload.get('message')}")
                    break
                result = payload.get("result") or []
                if not result:
                    break
                reached_cutoff = False
                for item in result:
                    bvid = str(item.get("bvid") or "")
                    created = item.get("pubdate")
                    if isinstance(created, (int, float)) and created > 0 and created < cutoff:
                        reached_cutoff = True
                        continue
                    if not bvid or bvid in seen or bvid in known or bvid in rb.EXCLUDE:
                        continue
                    seen.add(bvid)
                    uid = str(item.get("mid") or "")
                    v = cdp.normalize_item(item, uid, item.get("author"))
                    v["_uid"] = uid
                    out = rb.parse_video(v, tracks, karts)
                    # Videos surfaced by AI keywords may lack "AI" in title and
                    # description while carrying an AI video tag. Check tags for
                    # a bounded number of such candidates before discarding.
                    if out is None and "ai" in kw.lower() and tag_checks < 40:
                        if bvid not in tag_cache:
                            tag_checks += 1
                            tag_cache[bvid] = fetch_video_tags(conn, bvid)
                        tags = tag_cache[bvid]
                        if any(any(m in t.lower() for m in rb.AI_TAG_MARKERS) for t in tags):
                            v["tags"] = tags
                            out = rb.parse_video(v, tracks, karts)
                            if out is not None and "skip" not in out:
                                log(f"[discover] AI tag hit {bvid}: {tags} | {v['title']}")
                    if out is None:
                        continue
                    if "skip" in out:
                        log(f"[discover] skip {bvid}: {out['skip']} | {v['title']}")
                        continue
                    found.append({"video": v, "record": out["record"]})
                    log(f"[discover] HIT {bvid} {out['record']['record']} {out['record']['track']} "
                        f"| {out['record']['author']} | {v['title']}")
                num_pages = int(payload.get("numPages") or page)
                if reached_cutoff or page >= max_pages or page >= num_pages:
                    break
                gap = random.uniform(min_delay, max_delay)
                log(f"[discover] sleeping {gap:.1f}s")
                time.sleep(gap)
        return found

    return cdp.with_cdp(cdp_args, run)


def discover_ai_channels(cdp_args: Namespace, max_pages: int,
                         min_delay: float, max_delay: float,
                         cutoff: int) -> list[dict]:
    """Check recent uploads of known AI channels whose titles may omit 'AI'.

    Bilibili title search cannot find these videos; refreshing a small allowlist
    of channels by author name closes that gap without scanning every UP hourly.
    """
    known_uids = {p.stem.split("-", 1)[-1] for p in rb.RAW_DIR.glob("bili-*.json")}
    uids = sorted(uid for uid in rb.AI_CHANNEL_UIDS if uid in known_uids)
    if not uids:
        return []
    tracks, karts = rb.build_vocab()
    seen = known_bvs()
    found: list[dict] = []

    def run(conn: cdp.CDP) -> list[dict]:
        cdp.warmup(conn, None, cdp_args)
        for uid in uids:
            log(f"[ai-channel] uid={uid}")
            try:
                data = cdp.collect_one(conn, uid, None, max_pages, (min_delay, max_delay), cdp_args)
            except Exception as exc:
                log(f"[ai-channel] failed uid={uid}: {exc}")
                continue
            for v in data.get("videos") or []:
                bv = str(v.get("bvid") or "")
                created = v.get("created")
                if not bv or bv in seen:
                    continue
                seen.add(bv)
                if isinstance(created, (int, float)) and created > 0 and created < cutoff:
                    continue
                out = rb.parse_video(v, tracks, karts)
                if out is None:
                    continue
                if "skip" in out:
                    log(f"[ai-channel] skip {bv}: {out['skip']} | {v['title']}")
                    continue
                found.append({"video": v, "record": out["record"]})
                log(f"[ai-channel] HIT {bv} {out['record']['record']} {out['record']['track']} "
                    f"| {out['record']['author']} | {v['title']}")
        return found

    return cdp.with_cdp(cdp_args, run)


def merge_raw(uid: str, videos: list[dict], fetched_at: str) -> bool:
    path = rb.RAW_DIR / f"bili-{uid}.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        existing = {str(v.get("bvid")) for v in data.get("videos", [])}
        added = 0
        for v in videos:
            bv = str(v.get("bvid") or "")
            if bv and bv not in existing:
                data["videos"].append(v)
                existing.add(bv)
                added += 1
        if not added:
            return False
        data["count"] = len(data["videos"])
        data["fetched_at"] = fetched_at
        data["videos"].sort(key=lambda v: v.get("created") or 0, reverse=True)
    else:
        added = len(videos)
        data = {
            "uid": uid,
            "author": videos[0].get("author") if videos else None,
            "source": "bilibili-search-via-cdp",
            "space_url": f"https://space.bilibili.com/{uid}/upload/video",
            "fetched_at": fetched_at,
            "keyword": [],
            "count": len(videos),
            "videos": videos,
        }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"[raw] {path.name}: +{added} videos (total {len(data['videos'])})")
    return True


def collect_new_ups(cdp_args: Namespace, by_uid: dict[str, list[dict]],
                    max_pages: int, min_delay: float, max_delay: float) -> None:
    uids = list(by_uid)
    if not uids:
        return
    delay = (min_delay, max_delay)
    fetched_at = cdp.now_iso()

    def run(conn: cdp.CDP) -> None:
        cdp.warmup(conn, None, cdp_args)
        for idx, uid in enumerate(uids, 1):
            log(f"[new-up {idx}/{len(uids)}] collecting uid={uid}")
            try:
                data = cdp.collect_one(conn, uid, None, max_pages, delay, cdp_args)
            except Exception as exc:
                log(f"[new-up] failed uid={uid}: {exc}")
                data = {}
            videos = data.get("videos") or []
            if not videos:
                log(f"[new-up] no history for uid={uid}; keeping discovered video(s)")
                videos = by_uid[uid]
            merge_raw(uid, videos, data.get("fetched_at") or fetched_at)
            if idx < len(uids):
                time.sleep(random.uniform(min_delay, max_delay))

    cdp.with_cdp(cdp_args, run)


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def commit_and_push(count: int) -> None:
    status = git("status", "--porcelain", "--", "data/")
    if not status:
        log("[git] no data changes")
        return
    git("add", "--", "data/")
    msg = (
        f"[Data] Hourly discovery: {count} new record{'s' if count != 1 else ''}"
        if count
        else "[Data] Hourly discovery check: no new records"
    )
    git("commit", "-m", msg)
    log(f"[git] committed: {msg}")
    git("push", "origin", "master")
    log("[git] pushed to origin/master")


def main() -> int:
    ap = argparse.ArgumentParser(description="Hourly Bilibili whole-site PopKart AI video discovery")
    ap.add_argument("--keywords", nargs="+", default=DEFAULT_KEYWORDS)
    ap.add_argument("--max-pages", type=int, default=2, help="Search pages per keyword (default 2)")
    ap.add_argument("--page-size", type=int, default=20)
    ap.add_argument("--min-delay", type=float, default=2.0)
    ap.add_argument("--max-delay", type=float, default=4.0)
    ap.add_argument("--lookback-hours", type=float, default=6.0, help="Ignore results older than this")
    ap.add_argument("--up-max-pages", type=int, default=4, help="Pages per newly discovered UP")
    ap.add_argument("--write", action="store_true", help="Apply raw/DB updates (default dry-run)")
    ap.add_argument("--push", action="store_true", help="Commit and push data/ after --write")
    ap.add_argument("--cdp-port", type=int)
    ap.add_argument("--headful", action="store_true")
    ap.add_argument("--chrome")
    ap.add_argument("--user-data-dir")
    ap.add_argument("--keep-profile", action="store_true")
    ap.add_argument("--warmup", type=float, default=4.0)
    args = ap.parse_args()

    cdp_args = Namespace(
        cdp_port=args.cdp_port, headful=args.headful, chrome=args.chrome,
        user_data_dir=args.user_data_dir, keep_profile=args.keep_profile,
        warmup=args.warmup, uid=None, page_size=args.page_size,
    )
    cutoff = int((datetime.now(timezone.utc) - timedelta(hours=args.lookback_hours)).timestamp())

    hits = discover(cdp_args, args.keywords, args.max_pages, args.page_size,
                    args.min_delay, args.max_delay, cutoff)
    seen_bvs = {hit["video"].get("bvid") for hit in hits}
    for hit in discover_ai_channels(cdp_args, 1, args.min_delay, args.max_delay, cutoff):
        if hit["video"].get("bvid") not in seen_bvs:
            hits.append(hit)
            seen_bvs.add(hit["video"].get("bvid"))
    log(f"[discover] {len(hits)} clean new record candidate(s)")

    if not args.write:
        log("[dry-run] pass --write to apply")
        return 0

    fetched_at = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    by_uid: dict[str, list[dict]] = defaultdict(list)
    for hit in hits:
        v = dict(hit["video"])
        v.pop("_uid", None)
        uid = str(hit["record"].get("authorUrl") or v.get("authorUrl") or "").rstrip("/").rsplit("/", 1)[-1]
        if uid.isdigit():
            by_uid[uid].append(v)

    known_uids = {p.stem.split("-", 1)[-1] for p in rb.RAW_DIR.glob("bili-*.json")}
    new_uids = [uid for uid in by_uid if uid not in known_uids]
    for uid, videos in by_uid.items():
        if uid in known_uids:
            merge_raw(uid, videos, fetched_at)

    if new_uids:
        collect_new_ups(cdp_args, {uid: by_uid[uid] for uid in new_uids},
                        args.up_max_pages, args.min_delay, args.max_delay)

    # Always refresh updatedAt in the DB files, even with 0 new records, so the
    # site's "数据更新于" reflects the latest hourly check.
    subprocess.run([sys.executable, str(ROOT / "scripts" / "rebuild_db_from_raw.py"), "--write"],
                   cwd=ROOT, check=True)
    if args.push:
        commit_and_push(len(hits))
    log(f"[done] discovered={len(hits)} new_ups={len(new_uids)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
