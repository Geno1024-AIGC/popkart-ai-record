#!/usr/bin/env python3
"""
Upsert a PopKart AI record into data/records-all.json and rebuild data/records.json.

April Fool's cardboard kart (纸箱车) runs go into a separate data/cardboard.json
table and never appear in the main leaderboard or main all-records table.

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
- isBest is recomputed per (group, track) by fastest record time.
- data/records.json is rebuilt from best normal records.
- 纸箱车 records are kept separately in data/cardboard.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

THEMES = [
    "月光之城", "龙行华夏", "童话世界", "深渊之都", "滨海大道", "环游世界", "黄金文明", "奥林匹斯",
    "侏罗纪", "WKC", "精灵", "像素世界", "大城堡", "墓地", "刀剑", "城镇", "矿山", "森林",
    "海盗", "冰河", "冰山", "沙漠", "太空", "工厂", "反向",
]
THEME_ORDER = {t: i for i, t in enumerate(THEMES)}
# Gimmick karts whose runs belong in their own table, not the main leaderboard
# (April Fool's cardboard kart: very slow forward, reverse can reach 420).
SPECIAL_KART_GROUPS = {"纸箱车": "纸箱车"}
SPECIAL_GROUP = "纸箱车"

ROOT = Path(__file__).resolve().parent.parent
ALL_PATH = ROOT / "data" / "records-all.json"
BEST_PATH = ROOT / "data" / "records.json"
SPECIAL_PATH = ROOT / "data" / "cardboard.json"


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


def effective_group(row: dict) -> str | None:
    """Return the display/filter group, routing special karts to their own category."""
    kart = row.get("kart") or ""
    for key, group in SPECIAL_KART_GROUPS.items():
        if key in kart:
            return group
    return row.get("group")


def date_key(v: str | None) -> int:
    """Comparable YYYYMMDDHHmm key (works with both date-only and minute precision)."""
    digits = "".join(ch for ch in (v or "") if ch.isdigit())
    return int(digits[:12]) if len(digits) >= 8 else 0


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


def is_special(row: dict) -> bool:
    return effective_group(row) == SPECIAL_GROUP


def mark_best(rows: list[dict]) -> None:
    best: dict[tuple[str | None, str | None], int] = {}
    for row in rows:
        track = row.get("track")
        if not track:
            continue
        key = (effective_group(row), track)
        ms = to_ms(row.get("record"))
        if key not in best or ms < best[key]:
            best[key] = ms
    for row in rows:
        key = (effective_group(row), row.get("track"))
        row["isBest"] = key in best and to_ms(row.get("record")) == best[key]


def sort_all(rows: list[dict]) -> None:
    rows.sort(
        key=lambda r: (
            THEME_ORDER.get(effective_group(r), 999),
            r.get("track") or "",
            to_ms(r.get("record")),
            -date_key(r.get("publishedAt")),
        )
    )


def best_rows_of(rows: list[dict]) -> list[dict]:
    out = []
    seen: set[tuple[str | None, str | None]] = set()
    for row in rows:
        if not row.get("isBest"):
            continue
        key = (effective_group(row), row.get("track"))
        if not row.get("track") or key in seen:
            continue
        seen.add(key)
        out.append({k: v for k, v in row.items() if k != "isBest"})
    out.sort(
        key=lambda r: (
            THEME_ORDER.get(effective_group(r), 999),
            -date_key(r.get("publishedAt")),
        )
    )
    return out


def upsert(rec: dict, updated_at: str | None = None) -> dict:
    """Apply a record to the appropriate DB files and rebuild derived best tables."""
    key = norm_url(rec.get("videoUrl"))
    if not key:
        raise SystemExit("videoUrl is required")
    if not rec.get("track") or not rec.get("record"):
        raise SystemExit("track and record are required")

    all_data = load_json(ALL_PATH) if ALL_PATH.exists() else {}
    normal = [r for r in (all_data.get("records") or []) if isinstance(r, dict) and not is_special(r)]
    special_data = load_json(SPECIAL_PATH) if SPECIAL_PATH.exists() else {}
    special = [r for r in (special_data.get("records") or []) if isinstance(r, dict)]

    # Defensive migration: if any special row is still in records-all.json, move it.
    for row in (all_data.get("records") or []):
        if isinstance(row, dict) and is_special(row):
            special.append(row)

    target = special if is_special(rec) else normal
    other = normal if is_special(rec) else special
    # A video changing category leaves its old table.
    other = [r for r in other if norm_url(r.get("videoUrl")) != key]

    rec = {**rec, "group": effective_group(rec)}
    replaced = False
    for i, row in enumerate(target):
        if norm_url(row.get("videoUrl")) == key:
            target[i] = {**row, **rec}
            replaced = True
            break
    if not replaced:
        target.append(rec)

    for rows in (normal, special):
        mark_best(rows)
        sort_all(rows)

    if updated_at:
        all_data["updatedAt"] = updated_at
    updated = all_data.get("updatedAt")
    source = all_data.get("source") or special_data.get("source")

    save_json(ALL_PATH, {**all_data, "records": normal})
    best_data = load_json(BEST_PATH) if BEST_PATH.exists() else {}
    save_json(
        BEST_PATH,
        {"updatedAt": updated, "source": source or best_data.get("source"), "records": best_rows_of(normal)},
    )
    save_json(SPECIAL_PATH, {"updatedAt": updated, "source": source, "records": special})

    return {
        "action": "updated" if replaced else "added",
        "all": len(normal),
        "best": len(best_rows_of(normal)),
        "special": len(special),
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
    print(f"all={result['all']} best={result['best']} cardboard={result['special']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
