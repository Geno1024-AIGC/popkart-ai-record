#!/usr/bin/env python3
"""
Upsert a PopKart AI record into data/records-all.json and rebuild data/records.json.

This is a small local "interface" for adding/updating records without editing JSON by hand.

Examples:
  python3 scripts/upsert_record.py \
    --group 刀剑 --track "刀剑 龙之路" --record 0:56.976 \
    --kart "光明骑士 迅" --setup "无改、无飞宠" \
    --published-at 2026-12-21 --author Pionxzh \
    --author-url https://space.bilibili.com/126022916 \
    --video-url https://www.bilibili.com/video/BV1HhSAzpEk8/

  # Or pass a JSON object (fields same as above; camelCase or kebab/underscores accepted):
  python3 scripts/upsert_record.py --json '{"group":"城镇","track":"城镇 高速公路","record":"1:27.84","kart":"等离子 FXT-R","setup":null,"publishedAt":"2026-12-20","author":"yang5110","authorUrl":"https://space.bilibili.com/3546740623935638","videoUrl":"https://www.bilibili.com/video/BV1PkUjzbE6n/"}'

Notes:
- Dedup key is videoUrl (normalized, trailing slash ignored).
- isBest is recomputed per track by fastest record time.
- data/records.json is rebuilt from best records.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

THEMES = [
    "月光之城", "龙行华夏", "童话世界", "深渊之都", "滨海大道", "环游世界", "黄金文明", "奥林匹斯",
    "侏罗纪", "WKC", "精灵", "像素世界", "大城堡", "墓地", "刀剑", "城镇", "矿山", "森林",
    "海盗", "冰河", "冰山", "沙漠", "太空", "工厂",
]
THEME_ORDER = {t: i for i, t in enumerate(THEMES)}

ROOT = Path(__file__).resolve().parent.parent
ALL_PATH = ROOT / "data" / "records-all.json"
BEST_PATH = ROOT / "data" / "records.json"


def norm_url(url: str | None) -> str:
    return (url or "").strip().rstrip("/")


def to_ms(value: str | None) -> int:
    s = (value or "").strip()
    parts = s.split(":")
    if len(parts) == 2:
        try:
            m = int(parts[0])
            sec = float(parts[1])
            return int(round((m * 60 + sec) * 1000))
        except Exception:
            return 10**12
    if len(parts) == 3:
        try:
            h = int(parts[0])
            m = int(parts[1])
            sec = float(parts[2])
            return int(round((h * 3600 + m * 60 + sec) * 1000))
        except Exception:
            return 10**12
    return 10**12


def date_key(v: str | None) -> int:
    s = (v or "0000-00-00").replace("-", "")
    return int(s) if s.isdigit() else 0


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def pick(d: dict, *keys: str):
    for k in keys:
        if k in d:
            return d[k]
    return None


def record_from_args(args: argparse.Namespace) -> dict:
    if args.json:
        raw = json.loads(args.json)
        if not isinstance(raw, dict):
            raise SystemExit("--json must be a JSON object")
        rec = {
            "group": pick(raw, "group", "theme"),
            "track": pick(raw, "track"),
            "record": pick(raw, "record", "time", "bestRecord"),
            "kart": pick(raw, "kart", "car"),
            "setup": pick(raw, "setup", "modification"),
            "publishedAt": pick(raw, "publishedAt", "published_at", "date"),
            "author": pick(raw, "author", "uploader"),
            "authorUrl": pick(raw, "authorUrl", "author_url", "uploader_bilibili"),
            "videoUrl": pick(raw, "videoUrl", "video_url", "video"),
        }
    else:
        rec = {
            "group": args.group,
            "track": args.track,
            "record": args.record,
            "kart": args.kart,
            "setup": args.setup,
            "publishedAt": args.published_at,
            "author": args.author,
            "authorUrl": args.author_url,
            "videoUrl": args.video_url,
        }

    missing = [k for k in ["group", "track", "record", "publishedAt", "author", "videoUrl"] if not rec.get(k)]
    if missing:
        raise SystemExit(f"missing required fields: {', '.join(missing)}")
    # normalize empty optional strings
    for k in ["kart", "setup", "authorUrl"]:
        if rec.get(k) == "":
            rec[k] = None
    return rec


def upsert(rec: dict, updated_at: str | None = None) -> dict:
    """Apply a record to records-all.json and rebuild records.json. Returns a summary."""
    key = norm_url(rec.get("videoUrl"))
    if not key:
        raise SystemExit("videoUrl is required")
    if not rec.get("track") or not rec.get("record"):
        raise SystemExit("track and record are required")

    all_data = load_json(ALL_PATH)
    rows = all_data.get("records")
    if not isinstance(rows, list):
        raise SystemExit("data/records-all.json: records must be a list")

    replaced = False
    for i, row in enumerate(rows):
        if norm_url((row or {}).get("videoUrl")) == key:
            rows[i] = {**row, **rec}
            replaced = True
            break
    if not replaced:
        rows.append(rec)

    # recompute best per track
    best: dict[str, int] = {}
    for row in rows:
        track = row.get("track")
        ms = to_ms(row.get("record"))
        if not track:
            continue
        if track not in best or ms < best[track]:
            best[track] = ms
    for row in rows:
        row["isBest"] = to_ms(row.get("record")) == best.get(row.get("track"))

    # sort all records
    rows.sort(
        key=lambda r: (
            THEME_ORDER.get(r.get("group"), 999),
            r.get("track") or "",
            to_ms(r.get("record")),
            -date_key(r.get("publishedAt")),
        )
    )

    if updated_at:
        all_data["updatedAt"] = updated_at
    save_json(ALL_PATH, all_data)

    # rebuild best-only records.json
    best_rows = []
    seen_tracks: set[str] = set()
    for row in rows:
        if not row.get("isBest"):
            continue
        track = row.get("track")
        if not track or track in seen_tracks:
            continue
        seen_tracks.add(track)
        best_rows.append({k: v for k, v in row.items() if k != "isBest"})

    best_rows.sort(
        key=lambda r: (
            THEME_ORDER.get(r.get("group"), 999),
            -date_key(r.get("publishedAt")),
        )
    )

    best_data = load_json(BEST_PATH) if BEST_PATH.exists() else {}
    out = {
        "updatedAt": all_data.get("updatedAt"),
        "source": all_data.get("source") or best_data.get("source"),
        "records": best_rows,
    }
    save_json(BEST_PATH, out)

    return {
        "action": "updated" if replaced else "added",
        "all": len(rows),
        "best": len(best_rows),
        "track": rec["track"],
        "record": rec["record"],
        "author": rec.get("author"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Upsert a record into PopKart data JSON files.")
    ap.add_argument("--json", help="JSON object for the record")
    ap.add_argument("--group")
    ap.add_argument("--track")
    ap.add_argument("--record")
    ap.add_argument("--kart")
    ap.add_argument("--setup")
    ap.add_argument("--published-at")
    ap.add_argument("--author")
    ap.add_argument("--author-url")
    ap.add_argument("--video-url")
    ap.add_argument("--updated-at", help="Override updatedAt (ISO 8601). Defaults to existing value.")
    args = ap.parse_args()

    rec = record_from_args(args)
    result = upsert(rec, args.updated_at)
    print(f"{result['action']}: {result['track']} / {result['record']} / {result['author']}")
    print(f"all={result['all']} best={result['best']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
