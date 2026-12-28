#!/usr/bin/env python3
"""
Ingest a Bilibili BV into the PopKart DB, and check whether its UP is already covered.

Workflow:
1. Resolve the BV via Bilibili's view API inside the CDP browser session to get
   title, description, publish date and UP (mid + name).
2. Parse the video into a candidate record using the same rules as
   scripts/rebuild_db_from_raw.py (--apply writes it via upsert_record.py).
3. Check the UP's mid against all DB files and raw CDP caches. If the UP is new,
   --batch collects their upload history into data/raw/bili-<uid>.json and
   reports how many clean AI records can be added; --batch-apply writes them.

Examples:
  # Inspect a BV and check its UP (no writes)
  python3 scripts/ingest_bv.py --bv BV16D2LzjESa

  # Apply this BV; if the UP is new, also collect their history and report
  python3 scripts/ingest_bv.py --bv BV16D2LzjESa --apply --batch

  # Apply this BV and batch-upsert all clean AI records from a new UP
  python3 scripts/ingest_bv.py --bv BV16D2LzjESa --apply --batch --batch-apply
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cdp_bili_titles as cdp_mod
import parse_title as pt
import rebuild_db_from_raw as rb
import upsert_record as store


def fetch_view_meta(cdp: cdp_mod.CDP, bvid: str) -> dict:
    expr = (
        "(async () => {"
        f"const r = await fetch('https://api.bilibili.com/x/web-interface/view?bvid={bvid}', "
        "{credentials:'include'});"
        "return {httpStatus:r.status, body: await r.text()};"
        "})()"
    )
    res = cdp.evaluate(expr)
    if not res or res.get("httpStatus") != 200:
        raise RuntimeError(f"Bilibili view API failed: {res}")
    payload = json.loads(res["body"])
    if payload.get("code") != 0:
        raise RuntimeError(f"Bilibili view API error: {payload.get('code')} {payload.get('message')}")
    data = payload.get("data") or {}
    owner = data.get("owner") or {}
    pubdate = data.get("pubdate")
    published_at = (
        datetime.fromtimestamp(int(pubdate), timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
        if pubdate
        else None
    )
    return {
        "bvid": data.get("bvid") or bvid,
        "title": data.get("title") or "",
        "description": data.get("desc") or "",
        "publishedAt": published_at,
        "author": owner.get("name"),
        "uid": str(owner.get("mid") or ""),
        "authorUrl": f"https://space.bilibili.com/{owner['mid']}" if owner.get("mid") else None,
        "url": f"https://www.bilibili.com/video/{data.get('bvid') or bvid}/",
    }


def up_record_counts(uid: str) -> int:
    total = 0
    # records.json is derived from records-all.json; count only the two authoritative tables.
    for name in ("records-all.json", "cardboard.json", "personified.json"):
        path = ROOT / "data" / name
        if not path.exists():
            continue
        for row in store.load_json(path).get("records", []):
            if (row.get("authorUrl") or "").rstrip("/").endswith(f"/{uid}"):
                total += 1
    return total


def candidate_from_meta(meta: dict, tracks: dict, karts: dict) -> dict | None:
    video = {
        **meta,
        "_uid": meta["uid"],
    }
    out = rb.parse_video(video, tracks, karts)
    if out is None:
        return {"skip": "非 AI/成绩投稿"}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Ingest a Bilibili BV and check/batch-collect its UP")
    ap.add_argument("--bv", help="BV id or Bilibili video URL")
    ap.add_argument("--apply", action="store_true", help="Upsert the single BV's parsed record")
    ap.add_argument("--batch", action="store_true", help="If UP is new, collect their upload history (data/raw/)")
    ap.add_argument("--batch-apply", action="store_true", help="With --batch, upsert all clean AI records from that UP")
    ap.add_argument("--max-pages", type=int, default=4)
    ap.add_argument("--page-size", type=int, default=20)
    ap.add_argument("--min-delay", type=float, default=2.0)
    ap.add_argument("--max-delay", type=float, default=4.0)
    ap.add_argument("--warmup", type=float, default=3.0)
    ap.add_argument("--cdp-port", type=int)
    ap.add_argument("--chrome")
    ap.add_argument("--headful", action="store_true")
    ap.add_argument("--user-data-dir")
    ap.add_argument("--keep-profile", action="store_true")
    args = ap.parse_args()

    bvid_m = pt.BV_RE.search(args.bv or "")
    if not bvid_m:
        raise SystemExit("provide --bv with a BV id or Bilibili video URL")
    bvid = bvid_m.group(0)

    cdp_args = argparse.Namespace(
        cdp_port=args.cdp_port,
        chrome=args.chrome,
        headful=args.headful,
        user_data_dir=args.user_data_dir,
        keep_profile=args.keep_profile,
        warmup=args.warmup,
        page_size=args.page_size,
        out=None,
    )
    tracks, karts = rb.build_vocab()

    def run(cdp: cdp_mod.CDP) -> int:
        cdp_mod.warmup(cdp, None, cdp_args)
        meta = fetch_view_meta(cdp, bvid)
        print(f"[bv] {meta['title']}")
        print(f"[bv] {meta['publishedAt']}  {meta['author']} (uid={meta['uid']})  {meta['url']}")

        out = candidate_from_meta(meta, tracks, karts)
        if out is None:
            print("[bv] skipped: not an AI/record submission")
        elif "skip" in out:
            print(f"[bv] skipped: {out['skip']}")
        else:
            rec = out["record"]
            print(f"[bv] parsed: {rec['track']} {rec['record']} kart={rec.get('kart') or '—'} setup={rec.get('setup') or '—'}")
            if out["warnings"]:
                print(f"[bv] warnings: {', '.join(out['warnings'])}")
            if args.apply:
                rs = store.upsert(rec)
                print(f"[bv] applied: all={rs['all']} best={rs['best']} cardboard={rs['special']}")

        uid = meta["uid"]
        rows = up_record_counts(uid)
        raw_path = ROOT / "data" / "raw" / f"bili-{uid}.json"
        if rows:
            print(f"[up] {meta['author']} (uid={uid}) already in DB ({rows} rows)")
            return 0
        if raw_path.exists() and not args.batch:
            cache = store.load_json(raw_path).get("videos", [])
            print(f"[up] {meta['author']} (uid={uid}) has raw cache ({len(cache)} videos) but no DB rows")
            print("[up] pass --batch to re-collect or --batch-apply to upsert candidates from the cache")
            return 0

        print(f"[up] {meta['author']} (uid={uid}) NOT in DB — new UP")
        if not args.batch:
            print("[up] pass --batch to collect their upload history and preview batch candidates")
            return 0

        delay = (args.min_delay, args.max_delay)
        data = cdp_mod.collect_one(cdp, uid, None, args.max_pages, delay, cdp_args)
        raw_path = ROOT / "data" / "raw" / f"bili-{uid}.json"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[up] saved {len(data['videos'])} videos to {raw_path}")
        import build_ups

        store.save_json(build_ups.UPS_PATH, build_ups.build())
        print(f"[up] refreshed tracked UP list ({build_ups.UPS_PATH})")

        candidates: list[dict] = []
        for v in data["videos"]:
            parsed = rb.parse_video({**v, "_uid": uid}, tracks, karts)
            if parsed and "record" in parsed:
                candidates.append(parsed["record"])
        print(f"[up] clean AI candidates: {len(candidates)}/{len(data['videos'])}")
        for r in candidates[:20]:
            print(f"  {r['record']}  {r['track']}  {r.get('kart') or '—'}  {r['videoUrl']}")
        if len(candidates) > 20:
            print(f"  ... and {len(candidates) - 20} more")

        if args.batch_apply:
            for rec in candidates:
                store.upsert(rec)
            print(f"[up] batch-applied {len(candidates)} records")
        else:
            print("[up] pass --batch-apply to write these candidates to the DB")
        return 0

    return cdp_mod.with_cdp(cdp_args, run)


if __name__ == "__main__":
    raise SystemExit(main())
