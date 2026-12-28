#!/usr/bin/env python3
"""
Build data/ups.json: the list of tracked Bilibili UPs.

Sources:
- data/raw/bili-<uid>.json: UPs collected via CDP (authoritative tracked set)
- data/records-all.json, data/cardboard.json, data/personified.json: record/best counts per UP

By default prints a preview; pass --write to save data/ups.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import upsert_record as store

RAW_DIR = ROOT / "data" / "raw"
UPS_PATH = ROOT / "data" / "ups.json"


def uid_from_url(url: str | None) -> str:
    return (url or "").rstrip("/").split("/")[-1]


def build(updated_at: str | None = None) -> dict:
    raw: dict[str, dict] = {}
    for path in sorted(RAW_DIR.glob("bili-*.json")):
        data = store.load_json(path)
        uid = str(data.get("uid") or path.stem.split("-", 1)[-1])
        raw[uid] = data

    names: dict[str, str] = {}
    records_count: dict[str, int] = {}
    best_count: dict[str, int] = {}
    for name in ("records-all.json", "cardboard.json", "personified.json"):
        path = ROOT / "data" / name
        if not path.exists():
            continue
        for row in store.load_json(path).get("records", []):
            uid = uid_from_url(row.get("authorUrl"))
            if not uid.isdigit():
                continue
            if row.get("author") and uid not in names:
                names[uid] = row["author"]
            records_count[uid] = records_count.get(uid, 0) + 1
            if row.get("isBest"):
                best_count[uid] = best_count.get(uid, 0) + 1

    ups: list[dict] = []
    for uid, data in raw.items():
        ups.append(
            {
                "uid": uid,
                "name": names.get(uid) or data.get("author") or "—",
                "authorUrl": f"https://space.bilibili.com/{uid}",
                "recordCount": records_count.get(uid, 0),
                "bestCount": best_count.get(uid, 0),
                "collectedCount": len(data.get("videos") or []),
                "fetchedAt": data.get("fetched_at"),
            }
        )
    # Include DB-only UPs (e.g. before their raw cache is collected).
    for uid in records_count:
        if uid not in raw:
            ups.append(
                {
                    "uid": uid,
                    "name": names.get(uid) or "—",
                    "authorUrl": f"https://space.bilibili.com/{uid}",
                    "recordCount": records_count[uid],
                    "bestCount": best_count.get(uid, 0),
                    "collectedCount": 0,
                    "fetchedAt": None,
                }
            )

    ups.sort(key=lambda u: (-u["recordCount"], -u["collectedCount"], u["name"], u["uid"]))
    return {
        "updatedAt": updated_at or datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        "count": len(ups),
        "ups": ups,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the tracked UPs list (data/ups.json)")
    ap.add_argument("--write", action="store_true", help="Write data/ups.json")
    ap.add_argument("--updated-at", help="Override updatedAt (ISO 8601)")
    args = ap.parse_args()

    data = build(args.updated_at)
    print(f"tracked UPs: {data['count']}  videos: {sum(u['collectedCount'] for u in data['ups'])}  "
          f"records: {sum(u['recordCount'] for u in data['ups'])}")
    for u in data["ups"]:
        print(f"  {u['uid']:<18} {u['name']:<18} records={u['recordCount']:<3} "
              f"best={u['bestCount']:<3} videos={u['collectedCount']:<3} {u['fetchedAt'] or '-'}")
    if args.write:
        store.save_json(UPS_PATH, data)
        print(f"\n[written] {UPS_PATH}")
    else:
        print("\n[dry-run] nothing written; pass --write to apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
