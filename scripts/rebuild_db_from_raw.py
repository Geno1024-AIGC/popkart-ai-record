#!/usr/bin/env python3
"""
Rebuild the PopKart AI record DB strictly from CDP-collected Bilibili videos.

Inputs : data/raw/bili-<uid>.json (produced by scripts/cdp_bili_titles.py --all-recorded)
Outputs: data/records-all.json (all AI records + isBest)
         data/records.json     (best record per track)

The old database (which mixed user-supplied BVs and a GitHub index) is used only
for auditing coverage, never as a data source. By default this is a dry run;
pass --write to replace both DB files.

Selection rules:
- Only videos collected from the UPs already in the old DB (data/raw/bili-*.json).
- Only AI runs: title/description carries an AI/TAS/GPT/RL/training marker, or
  the UP is a known AI record channel whose titles omit the word "AI".
- Human reference times (e.g. "[人类2.04.93]") are never chosen as the record.
- Non-comparable runs (倒跑 driving trick, multi-kart races, ambiguous tracks) are
  excluded and listed in the audit. The April Fool's cardboard kart (纸箱车) is
  inherently reverse-driven and exempt from the 倒跑 exclusion; its runs go into
  data/cardboard.json. "滑滑卡丁车" is an UP's joking title prefix, and "反向"
  marks a reverse-layout track category ("反向 <赛道>"), both kept as normal runs.
- Track / kart / time overrides are allowed only when backed by the video's own
  title or description (see OVERRIDES).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import parse_title as pt
import track_vocab as tv
import upsert_record as store

RAW_DIR = ROOT / "data" / "raw"

AI_MARKERS = (
    "ai", "tas", "gpt", "拟人", "类人", "强化学习", "机器学习", "神经网络",
    "ppo", "kartsim", "训练", "算法", "大模型", "claude", "rl",
)
# Bilibili video tags can declare an AI run even when the title/description omit
# "AI" (e.g. 半时方糖 tags every record video "跑跑卡丁车AI" / "AI玩游戏").
AI_TAG_MARKERS = (
    "跑跑卡丁车ai", "ai跑跑卡丁车", "ai跑跑", "ai玩游戏", "ai纪录",
    "ai记录", "ai车手", "kartsim", "强化学习", "机器学习", "神经网络",
)
# UPs whose record videos often do not spell "AI" in the title/description.
AI_CHANNEL_UIDS = {
    "217098121",  # 云霄9653
    "2503223",    # 腹黑的轩轩（部分成绩视频标题/简介不写 AI）
    "176058304",  # 半时方糖（人工复核确认为 AI 实录，标题/简介未写 AI）
}
# Human submission / practice series that never belong in the AI DB.
HUMAN_SERIES = ("个人集气", "龟速练车")
# Title marker for the 倒跑 driving trick (not a track category). Cardboard kart
# runs are exempt because 纸箱车 is inherently reverse-driven; "反向" is a valid
# reverse-layout track category handled by parse_title.extract_track, and
# "滑滑卡丁车" is an UP's joking title prefix.
NON_STANDARD_MARKERS = ("倒跑",)

# Full canonical track list (Wiki 赛道列表, normal + reverse-layout tracks).
# Historical DB names are kept as aliases so existing records stay stable.
CANONICAL_TRACKS: list[tuple[str, str]] = (
    tv.CANONICAL_TRACKS
    + tv.LEGACY_TRACKS
    + [("反向", name) for name in tv.REVERSE_TRACKS]
)

CANONICAL_KARTS: list[str] = [
    "疾影 迅", "光明骑士 迅", "白骑士", "黄金风翼 V1", "等离子 FXT-R",
    "极影（投稿用名）", "低音炮 V1", "诛仙四剑讯", "残破玩偶宝宝 迅",
    "纸箱车", "阿特密斯 V1", "阿斯特拉：钻石 迅", "耀竹飞车 迅",
    "摇摇木马 迅", "黄金游侠 SRR", "合金 E2",
]

# Videos excluded because they are not comparable standard-direction AI records.
EXCLUDE: dict[str, str] = {
    "BV1sCUDzdEPq": "8台黄金SRR对抗赛，非单车单图成绩",
    "BV15xCYz2EfW": "「矿山捷径」赛道指代不明确",

    "BV1bwUezSE7j": "「密码空间」赛道无法确认",
    "BV1nbkYzDEQm": "标题与简介均未给出赛道",
    "BV1JxUPzQEoB": "「海盗缝合图」非标准赛道",
}

# Field corrections sourced from the video's own title / description.
# Values: time (normalized m:ss.xx/xxx), track (group, full), kart, setup extras.
OVERRIDES: dict[str, dict] = {
    # 云霄9653 comparison titles: first time is AI, bracketed time is human reference.
    "BV1HiSTzvECM": {"time": "1:58.96", "track": ("冰山", "冰山 滑雪场")},
    "BV1KjUSzxEVe": {"time": "2:04.760", "track": ("精灵", "精灵 海底神殿")},
    "BV1MWUyzLEr9": {"time": "1:47.52", "track": ("海盗", "海盗 宝藏迷宫")},
    "BV1pRS7zAESD": {"time": "1:59.76", "track": ("奥林匹斯", "奥林匹斯 神殿")},
    # Short track names expanded using the title/description context.
    "BV1uw1mzjEUU": {"track": ("大城堡", "大城堡 秘密的地下室")},
    "BV12XCqzCETM": {"track": ("矿山", "矿山 曲折滑坡")},
    "BV1BrmmziEBx": {"track": ("龙行华夏", "龙行华夏 龙之都市")},
    "BV17P1WzoEbT": {"track": ("海盗", "海盗 绝壁海湾"), "kart": "疾影 迅"},
    "BV1hkC2zGEzS": {"track": ("龙行华夏", "龙行华夏 天门山奇观之旅"), "kart": "光明骑士 迅"},
    # Description-only records: title has no time and/or track, but the uploader's
    # own description explicitly states the single-kart time trial result.
    "BV1DwsB6XEPP": {"time": "1:39.84", "track": ("城镇", "城镇 手指"), "kart": "练习卡丁车 V1"},
    "BV1UPsB6nECv": {"time": "1:08.52", "track": ("城镇", "城镇 运河"), "kart": "练习卡丁车 V1"},
    "BV1VRsq6tE6o": {"time": "1:42.30", "track": ("城镇", "城镇 高速公路"), "kart": "练习卡丁车 V1"},
    "BV1wnyuzdECN": {"time": "1:40.97", "track": ("城镇", "城镇 高速公路"), "kart": "练习卡丁车 V1"},
    "BV1y7ynz4Ewo": {"time": "1:40.54", "track": ("城镇", "城镇 高速公路"), "kart": "练习卡丁车 V1"},
    "BV1Y6ynzrEsP": {"time": "1:35.93", "track": ("城镇", "城镇 高速公路"), "kart": "疾影 迅"},
    "BV1pwydzsEyi": {"time": "1:22.27", "track": ("城镇", "城镇 高速公路"), "kart": "纸箱车"},
    "BV17Yk9zBEaD": {"time": "1:25.85", "track": ("龙行华夏", "龙行华夏 武当山道之韵")},
    "BV1GHCLzxEqU": {"time": "1:26.944", "track": ("森林", "森林 崎岖下山道"), "kart": "光明骑士 迅"},
    "BV1S7UJzGELZ": {"time": "2:15.640", "track": ("沙漠", "沙漠 旋转工地"), "kart": "雷霆 R4"},
    "BV1viUfzYEDH": {"time": "2:25.88", "track": ("沙漠", "沙漠 被遗忘的记忆"), "kart": "光明骑士 迅"},
    # User-confirmed AI records; title compares AI vs human time (first time is AI).
    "BV1CL2YzPENs": {"time": "1:32.36", "track": ("冒险岛", "冒险岛 拉克兰噩梦时间塔")},
    "BV15Fm3zfEiY": {"time": "1:52.76", "track": ("童话世界", "童话世界 彩虹之门")},
    "BV1LR2ez4ExK": {"time": "1:20.71", "track": ("月光之城", "月光之城 浮空要塞")},
    "BV1Ha2DzjE7d": {"time": "1:32.80", "track": ("神之国度", "神之国度 奥丁宫殿")},
    "BV1y722zgEyp": {"time": "1:43.44", "track": ("海盗", "海盗 绝壁海湾")},
    "BV1CR2gzuEmV": {"time": "1:00.97", "track": ("环游世界", "环游世界 里约滑坡")},
    "BV1GK2NzqEoz": {"time": "1:20.20", "track": ("神之国度", "神之国度 诸神世界")},
    # Kart / setup names taken from the description.
    "BV1ytmozTEUD": {"kart": "黄金风翼 V1", "setup": "无改、无飞宠"},
    "BV1CkCbzEE1n": {"kart": "残破玩偶宝宝 迅"},
    "BV12p1czLEDw": {"kart": "诛仙四剑讯"},
    "BV155CozGEi6": {"kart": "疾影 迅"},
    "BV19gCFzmEUW": {"kart": "疾影 迅"},
}


def build_vocab() -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """Static vocabularies, independent of the current DB contents."""
    tracks = dict(pt.TRACK_ALIASES)
    # Normal tracks first, then reverse-layout tracks ("反向 <track>"). The
    # slightly longer reverse keys win on full-name matches, while explicit
    # TRACK_ALIASES / OVERRIDES below pin down shorthand titles.
    for group, full in CANONICAL_TRACKS:
        if not full.startswith("反向 "):
            tracks[pt.compact(full)] = (group, full)
    for group, full in CANONICAL_TRACKS:
        if full.startswith("反向 "):
            tracks[pt.compact(full)] = (group, full)
    # Short (theme-less) aliases are added only when unambiguous across the full
    # vocabulary; e.g. "运河" alone would collide between 城镇 运河 and
    # 龙行华夏 龙之运河, so those tracks must be written with their theme.
    short_counts: dict[str, set[str]] = {}
    for group, full in CANONICAL_TRACKS:
        if " " in full and not full.startswith("反向 "):
            short_counts.setdefault(pt.compact(full.split(" ", 1)[1]), set()).add(full)
    for group, full in CANONICAL_TRACKS:
        if " " in full and not full.startswith("反向 "):
            short = pt.compact(full.split(" ", 1)[1])
            if len(short_counts.get(short, ())) == 1:
                tracks[short] = (group, full)
    # Short reverse forms like "反向城镇公路" / "反向沙漠旋转工地" are also valid
    # aliases, since they explicitly carry the 反向 marker.
    for group, full in CANONICAL_TRACKS:
        if full.startswith("反向 "):
            tracks[pt.compact(full.replace("反向 ", "反向", 1))] = (group, full)
    # Explicit aliases (including the few intentionally ambiguous short forms)
    # always take precedence over generated short keys.
    tracks.update(pt.TRACK_ALIASES)
    karts = dict(pt.KART_ALIASES)
    for kart in CANONICAL_KARTS:
        karts[pt.compact(kart).lower()] = kart
    return tracks, karts


def bvid_of(value: str | None) -> str:
    m = pt.BV_RE.search(value or "")
    return m.group(0) if m else ""


def published_at_of(v: dict) -> str | None:
    """Minute-precision publish time (UTC+8) from the raw CDP `created` timestamp."""
    created = v.get("created")
    if isinstance(created, (int, float)) and created > 0:
        tz = timezone(timedelta(hours=8))
        return datetime.fromtimestamp(int(created), tz).strftime("%Y-%m-%d %H:%M")
    return v.get("publishedAt")


def load_raw() -> list[dict]:
    files = sorted(RAW_DIR.glob("bili-*.json"))
    if not files:
        raise SystemExit(f"no raw files in {RAW_DIR}; run scripts/cdp_bili_titles.py --all-recorded first")
    videos: list[dict] = []
    seen: set[str] = set()
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        for v in data.get("videos", []):
            bvid = str(v.get("bvid") or "")
            if not bvid or bvid in seen:
                continue
            seen.add(bvid)
            v = dict(v)
            v["_uid"] = str(data.get("uid") or "")
            videos.append(v)
    return videos


def is_ai_candidate(v: dict) -> bool:
    title = v.get("title") or ""
    text = (title + " " + (v.get("description") or "")).lower()
    if any(s in title for s in HUMAN_SERIES) and "ai车手" not in title.lower():
        return False
    if str(v.get("_uid")) in AI_CHANNEL_UIDS:
        return True
    if any(m in text for m in AI_MARKERS):
        return True
    tags = " ".join(str(t).lower() for t in (v.get("tags") or []))
    if any(m in tags for m in AI_TAG_MARKERS):
        return True
    # AI vs human title without an explicit AI keyword (TGG总冠军低调).
    if "你快我" in title and "我回你" in title:
        return True
    return False


def parse_video(v: dict, tracks: dict, karts: dict) -> dict | None:
    bvid = str(v.get("bvid") or "")
    if bvid in EXCLUDE:
        return {"skip": EXCLUDE[bvid]}
    if not is_ai_candidate(v):
        return None

    title = v.get("title") or ""
    # 纸箱车（愚人节车）本身靠倒跑跑成绩，不适用「倒跑」排除规则。
    if any(m in title for m in NON_STANDARD_MARKERS) and "纸箱车" not in title:
        return {"skip": "倒跑（非正向成绩）"}
    if any(m in title for m in ("对抗赛", "同场竞速", "同场对抗", "AI对抗")):
        return {"skip": "多车对抗赛，非单车单图成绩"}
    override = OVERRIDES.get(bvid, {})
    record_time, time_warnings = pt.extract_time(title)
    if "time" in override:
        record_time, time_warnings = override["time"], []
    group, track, track_warnings = pt.extract_track(title, tracks)
    if "track" in override:
        group, track, track_warnings = (*override["track"], [])
    kart, kart_warnings = pt.extract_kart(title, karts)
    if "kart" in override:
        kart, kart_warnings = override["kart"], []

    warnings = time_warnings + track_warnings + kart_warnings
    if "time_ambiguous" in warnings:
        return {"skip": "多个候选时间，未确认"}
    if "time_suspicious" in warnings:
        return {"skip": "时间格式可疑"}
    if not record_time or not track:
        return {"skip": "无法解析时间/赛道"}

    group = store.effective_group({"group": group, "kart": kart})
    setup = pt.extract_setup(title, kart, v.get("description"))
    extras = override.get("setup")
    if extras:
        setup = "；".join(x for x in [setup, extras] if x)

    rec = {
        "group": group,
        "track": track,
        "record": record_time,
        "kart": kart,
        "setup": setup,
        "publishedAt": published_at_of(v),
        "author": v.get("author"),
        "authorUrl": v.get("authorUrl"),
        "videoUrl": v.get("url") or f"https://www.bilibili.com/video/{bvid}/",
    }
    tags = pt.extract_track_tags(title, tracks)
    if tags:
        rec["tags"] = tags
    return {"record": rec, "warnings": warnings}


def main() -> int:
    ap = argparse.ArgumentParser(description="Rebuild PopKart DB from CDP raw data")
    ap.add_argument("--write", action="store_true", help="Replace data/records-all.json, data/records.json and data/cardboard.json")
    ap.add_argument("--updated-at", help="Override updatedAt (ISO 8601)")
    args = ap.parse_args()

    videos = load_raw()
    tracks, karts = build_vocab()
    records: list[dict] = []
    skips: list[tuple[str, str]] = []
    seen_bvs: set[str] = set()

    for v in videos:
        out = parse_video(v, tracks, karts)
        if out is None:
            continue
        if "skip" in out:
            skips.append((v.get("bvid") or "", out["skip"]))
            continue
        rec = out["record"]
        key = bvid_of(rec["videoUrl"]) or str(v.get("bvid"))
        if key in seen_bvs:
            continue
        seen_bvs.add(key)
        records.append({"data": rec, "warnings": out["warnings"]})

    old = store.load_json(store.ALL_PATH)
    old_rows = old.get("records", [])
    for path in store.AUX_PATHS:
        if path.exists():
            old_rows = old_rows + store.load_json(path).get("records", [])
    old_bvs = {bvid_of(r.get("videoUrl")) for r in old_rows}
    missing = [r for r in old_rows if bvid_of(r.get("videoUrl")) not in seen_bvs]
    old_tracks = {r.get("track") for r in old_rows}
    new_tracks = sorted({r["data"]["track"] for r in records} - old_tracks)
    removed_tracks = sorted(old_tracks - {r["data"]["track"] for r in records})
    old_karts = {r.get("kart") for r in old_rows}
    new_karts = sorted({r["data"]["kart"] for r in records} - old_karts - {None})

    print(f"raw videos: {len(videos)} from {len(list(RAW_DIR.glob('bili-*.json')))} UPs")
    print(f"old DB BV coverage in raw: {len(old_bvs & {v.get('bvid') for v in videos})}/{len(old_bvs)}")
    print(f"parsed AI records: {len(records)}")
    print(f"skipped excluded/ambiguous: {len(skips)}")
    for reason, count in Counter(r for _, r in skips).most_common():
        print(f"  SKIP {reason}: {count}")
    print(f"old DB records not in rebuilt set: {len(missing)}")
    for r in missing:
        print(f"  LOST {r.get('track')} {r.get('record')} {r.get('author')} {r.get('videoUrl')}")
    print(f"new tracks: {len(new_tracks)}  {new_tracks}")
    print(f"tracks no longer present: {removed_tracks}")
    print(f"new karts: {new_karts}")
    print("warnings among parsed:", dict(Counter(w for r in records for w in r["warnings"])))

    if not args.write:
        print("\n[dry-run] nothing written; pass --write to apply")
        return 0

    clean = [r["data"] for r in records]
    normal = [r for r in clean if store.category(r) == "normal"]
    special = [r for r in clean if store.category(r) == "special"]
    personified = [r for r in clean if store.category(r) == "personified"]
    for rows in (normal, special, personified):
        store.mark_best(rows)
        store.sort_all(rows)

    source = {
        "name": "Bilibili",
        "note": "数据由 AI 从 B 站公开视频整理，可能存在识别/录入错误，请以原视频为准。",
        "method": "采集 UP 主投稿标题 + 规则解析（scripts/rebuild_db_from_raw.py）",
        "references": [
            f"https://space.bilibili.com/{json.loads(p.read_text(encoding='utf-8'))['uid']}"
            for p in sorted(RAW_DIR.glob("bili-*.json"))
        ],
    }
    updated_at = args.updated_at or datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    store.save_json(store.ALL_PATH, {"updatedAt": updated_at, "source": source, "records": normal})
    best_rows = store.best_rows_of(normal)
    store.save_json(store.BEST_PATH, {"updatedAt": updated_at, "source": source, "records": best_rows})
    store.save_json(store.SPECIAL_PATH, {"updatedAt": updated_at, "source": source, "records": special})
    store.save_json(store.PERSONIFIED_PATH, {"updatedAt": updated_at, "source": source, "records": personified})

    import build_ups

    ups_data = build_ups.build(updated_at)
    store.save_json(build_ups.UPS_PATH, ups_data)
    print(
        f"\n[written] all={len(normal)} best={len(best_rows)} "
        f"tracks={len({r['track'] for r in normal})} cardboard={len(special)} "
        f"personified={len(personified)} ups={ups_data['count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
