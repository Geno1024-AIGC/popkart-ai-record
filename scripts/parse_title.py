#!/usr/bin/env python3
"""
Parse Bilibili PopKart AI video titles into candidate record rows.

Rule-based (no LLM / network required for --title): extracts record time, track,
kart and attributes (setup conditions, 拟人, etc.) from a title, and reports anything
that needs review.
Optionally fetches metadata for a BV id from the public video page (--bv) and
applies clean results directly into data/records*.json (--apply).

Examples:
  python3 scripts/parse_title.py --bv BV16D2LzjESa --apply
  python3 scripts/parse_title.py --title '[跑跑卡丁车] 矿山曲折滑坡-AI-低音炮V1无改-1.00.06' \
      --video-url https://www.bilibili.com/video/BV16D2LzjESa/ \
      --published-at 2026-12-27 --author 腹黑的轩轩 \
      --author-url https://space.bilibili.com/2503223 --apply
  python3 scripts/parse_title.py --stdin < titles.txt

Notes:
- Track / kart vocabularies are derived from data/records-all.json plus aliases,
  so adding a new track or kart to the dataset automatically extends matching.
- Non-official FXT-R and TAS hints are appended to setup automatically.
- Ambiguous results (missing time/track, multiple times) are flagged and never
  auto-applied unless --force is passed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import upsert_record as store

ROOT = Path(__file__).resolve().parent.parent

# Track aliases not derivable from canonical names in data/records-all.json.
TRACK_ALIASES: dict[str, tuple[str, str]] = {
    # Shorthand seen in titles (no theme prefix / ambiguous name)
    "拉时间塔": ("冒险岛", "冒险岛 拉克兰噩梦时间塔"),
    "时间塔": ("冒险岛", "冒险岛 拉克兰噩梦时间塔"),
    "长城": ("城镇", "城镇 万里长城"),
    "城高": ("城镇", "城镇 高速公路"),
    "成高": ("城镇", "城镇 高速公路"),
    "城镇高速": ("城镇", "城镇 高速公路"),
    "矿山曲折": ("矿山", "矿山 曲折滑坡"),
    "矿曲": ("矿山", "矿山 曲折滑坡"),
    "龙之路": ("刀剑", "刀剑 龙之路"),
    "武当山道之韵": ("龙行华夏", "龙行华夏 武当山道之韵"),
    "云中峡谷": ("刀剑", "刀剑 云中峡谷"),
    "哀歌绝壁": ("森林", "森林 哀歌绝壁"),
    "无限运河": ("城镇", "城镇 无限运河"),
    "比萨斜塔": ("城镇", "城镇 比萨斜塔"),
    "11城": ("城镇", "城镇 十一城"),
    # Aliases seen in CDP-collected UP titles (not always carrying the theme prefix).
    "龙行华夏都市": ("龙行华夏", "龙行华夏 龙之都市"),
    "龙之都市": ("龙行华夏", "龙行华夏 龙之都市"),
    "街头狂飙": ("龙行华夏", "龙行华夏 街头狂飙"),
    "天门山奇观之旅": ("龙行华夏", "龙行华夏 天门山奇观之旅"),
    "森林发卡": ("森林", "森林 发夹"),
    "森林发夹": ("森林", "森林 发夹"),
    "秘密地下室": ("大城堡", "大城堡 秘密的地下室"),
    "未完成的第五区": ("工厂", "工厂 未完的第五区"),
    "矿山冶炼厂": ("矿山", "矿山 冶炼厂"),
    "矿物传送带": ("矿山", "矿山 矿物传送带"),
    "沙漠古老水渠": ("沙漠", "沙漠 古老水渠"),
    "古老水渠": ("沙漠", "沙漠 古老水渠"),
    "巨大炼油厂": ("沙漠", "沙漠 巨大炼油厂"),
    "沙漠炼油厂": ("沙漠", "沙漠 巨大炼油厂"),
    "冰河滑雪场": ("冰山", "冰山 滑雪场"),
    "冰河破碎雪原": ("冰河", "冰河 破碎雪原"),
    "破碎雪原": ("冰河", "冰河 破碎雪原"),
    "月光秘密通道": ("月光之城", "月光之城 秘密通道"),
    "秘密通道": ("月光之城", "月光之城 秘密通道"),
    "太空蜿蜒": ("太空", "太空 蜿蜒跑道"),
    "太空回旋走廊": ("太空", "太空 回旋走廊"),
    "回旋走廊": ("太空", "太空 回旋走廊"),
    "极限竞技场": ("城镇", "城镇 极限竞技场"),
    "城镇破碎手指": ("城镇", "城镇 破碎的手指"),
    "赛道9": ("滨海大道", "滨海大道 赛道9"),
    "大海盗船长": ("海盗", "海盗 大海盗船长"),
    "峭壁瞭望塔": ("海盗", "海盗 峭壁瞭望塔"),
    "破裂海浪": ("海盗", "海盗 破裂海浪"),
    "海盜破裂海浪": ("海盗", "海盗 破裂海浪"),
    "绝望之地下墓穴": ("墓地", "墓地 绝望之地下墓穴"),
    "亡者之爪": ("墓地", "墓地 亡者之爪"),
    "王者之爪": ("墓地", "墓地 亡者之爪"),
    "幽暗峡谷": ("墓地", "墓地 幽暗峡谷"),
    "恐龙岛大冒险": ("侏罗纪", "侏罗纪 恐龙岛大冒险"),
    "黄金坐标": ("黄金文明", "黄金文明 黄金坐标"),
    "奥林匹斯神殿": ("奥林匹斯", "奥林匹斯 神殿"),
    "狮城狂飙": ("WKC", "WKC 狮城狂飙"),
    "沙场拉力": ("WKC", "WKC 沙场拉力"),
    "铃鹿赛道": ("WKC", "WKC 铃鹿赛道"),
    "海底神殿": ("精灵", "精灵 海底神殿"),
    "龙之遗迹": ("龙行华夏", "龙行华夏 龙之遗迹"),
    "命运之桥": ("城镇", "城镇 命运之桥"),
    "像素工厂玩具世界": ("像素世界", "像素世界 玩具工厂"),
}

# Kart aliases (compact/lowercase keys) -> canonical kart name.
KART_ALIASES: dict[str, str] = {
    "等离子fxt-r": "等离子 FXT-R",
    "等離子fxt-r": "等离子 FXT-R",
    "等离子fxtr": "等离子 FXT-R",
    "fxt-r": "等离子 FXT-R",
    "低音炮v1": "低音炮 V1",
    "低音炮": "低音炮 V1",
    "光明骑士迅": "光明骑士 迅",
    "光明骑士": "光明骑士 迅",
    "疾影迅": "疾影 迅",
    "疾影": "疾影 迅",
    "黄金风翼v1": "黄金风翼 V1",
    "黄金风翼": "黄金风翼 V1",
    "极影": "极影（投稿用名）",
    "白骑士": "白骑士",
    "纸箱车": "纸箱车",
    "尖峰prol3": "尖峰 PRO L3",
    "尖峰pro": "尖峰 PRO L3",
    "黑骑士v1": "黑骑士 V1",
    "黑骑士": "黑骑士 V1",
    "耀竹飞车迅": "耀竹飞车 迅",
    "摇摇木马迅": "摇摇木马 迅",
    "阿斯特拉钻石迅": "阿斯特拉：钻石 迅",
    "疾影讯": "疾影 迅",
    "光明骑士讯": "光明骑士 迅",
    "低音砲v1": "低音炮 V1",
    "低音砲": "低音炮 V1",
    "阿特密斯v1": "阿特密斯 V1",
    "阿特密斯": "阿特密斯 V1",
    "诛仙四剑讯": "诛仙四剑讯",
    "诛仙四剑迅": "诛仙四剑讯",
    "诛仙四剑": "诛仙四剑讯",
    "诛仙": "诛仙四剑讯",
    "黄金游侠srr": "黄金游侠 SRR",
    "残破玩偶宝宝迅": "残破玩偶宝宝 迅",
    "合金e2": "合金 E2",
    "合金": "合金 E2",
}

# Record-time shapes: m:ss.xx, m:ss.xxx, m:ss:xx, m.ss.xx, m分ss秒xx.
TIME_RE = re.compile(
    r"(?<!\d)(?P<m>\d{1,2})(?::|：|\.|分)(?P<s>\d{2})(?::|：|\.|秒)(?P<f>\d{2,3})(?!\d)"
)
# Sub-minute times like "58.28" -> "0:58.28"; only tried when no m:ss.xx exists.
SHORT_TIME_RE = re.compile(
    r"(?<![0-9:：.．分秒])(?P<s>\d{2})[.．](?P<f>\d{2,3})(?![0-9:：.．分秒])"
)
# Sub-minute Chinese form like "40秒368" -> "0:40.368".
SHORT_SEC_RE = re.compile(r"(?<![0-9:：.．分])(?P<s>\d{1,2})秒(?P<f>\d{2,3})(?!\d)")
BV_RE = re.compile(r"(?:BV[0-9A-Za-z]{10})")
# Reverse-layout tracks (e.g. "[反向] 森林 发夹") are their own track category,
# not a non-standard driving direction. Strip the surrounding brackets so the
# marker sticks to the track alias during matching.
REVERSE_TAG_RE = re.compile(r"[\[【（(]\s*反向\s*[\]】）)]")
# Description only counts as 拟人 when it explicitly declares this run's driving
# style; a general mention of "拟人训练" (training in progress) is not enough.
PERSONIFIED_DESC_RE = re.compile(r"拟人(?:跑法|驾驶|档)|类人(?:跑法|vs)", re.I)


@dataclass
class Parsed:
    record: dict
    warnings: list[str] = field(default_factory=list)
    title: str = ""

    @property
    def clean(self) -> bool:
        blocking = {"time_missing", "time_ambiguous", "track_unknown"}
        return not (blocking & set(self.warnings))

    def to_dict(self) -> dict:
        return {"title": self.title, "record": self.record, "warnings": self.warnings, "clean": self.clean}


# Traditional characters seen in titles (mostly Taiwan/HK uploads) mapped to the
# simplified forms used by canonical track / kart names.
TRAD_TO_SIMP = str.maketrans({
    "濱": "滨", "賽": "赛", "風": "风", "盜": "盗", "寶": "宝", "宮": "宫",
    "峽": "峡", "絕": "绝", "鎮": "镇", "萬": "万", "長": "长", "橋": "桥",
    "煉": "炼", "廠": "厂", "礦": "矿", "採": "采", "徑": "径", "傳": "传",
    "帶": "带", "發": "发", "夾": "夹", "嶇": "岖", "懸": "悬", "樹": "树",
    "場": "场", "轉": "转", "彎": "弯", "區": "区", "陰": "阴", "龍": "龙",
    "華": "华", "當": "当", "韻": "韵", "頭": "头", "飆": "飙", "門": "门",
    "觀": "观", "遺": "遗", "跡": "迹", "話": "话", "淵": "渊", "線": "线",
    "環": "环", "遊": "游", "黃": "黄", "標": "标", "奧": "奥", "羅": "罗",
    "紀": "纪", "島": "岛", "險": "险", "獅": "狮", "戰": "战", "鈴": "铃",
    "靈": "灵", "劍": "剑", "雲": "云", "騎": "骑", "離": "离", "砲": "炮",
    "誅": "诛", "訊": "讯", "殘": "残", "鑽": "钻", "飛": "飞", "車": "车",
    "搖": "摇", "馬": "马", "俠": "侠", "紙": "纸", "無": "无", "寵": "宠",
    "裝": "装", "擬": "拟", "類": "类", "練": "练", "習": "习", "簽": "签",
    "隊": "队", "級": "级", "軌": "轨", "燈": "灯",
})


def compact(text: str) -> str:
    """NFKC normalize, fold traditional variants, unify separators and drop whitespace."""
    s = unicodedata.normalize("NFKC", text or "").translate(TRAD_TO_SIMP)
    s = s.replace("：", ":").replace("．", ".").replace("。", ".")
    return re.sub(r"\s+", "", s)


def build_vocab() -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """Build track and kart lookup tables from existing data + aliases."""
    tracks = dict(TRACK_ALIASES)
    karts = dict(KART_ALIASES)
    data = store.load_json(store.ALL_PATH)
    for row in data.get("records", []):
        full = row.get("track")
        group = row.get("group")
        if full and group:
            short = full.split(" ", 1)[-1]
            tracks[compact(full)] = (group, full)
            tracks[compact(short)] = (group, full)
        # Prefer names actually used in the dataset over generic aliases.
        kart = row.get("kart")
        if kart:
            karts[compact(kart).lower()] = kart
    return tracks, karts


def extract_time(text: str) -> tuple[str | None, list[str]]:
    """Extract and normalize the record time, flagging ambiguity."""
    warnings: list[str] = []
    matches = list(TIME_RE.finditer(text or ""))
    if not matches:
        short = list(SHORT_TIME_RE.finditer(text or ""))
        if short:
            m = short[0]
            return f"0:{int(m.group('s')):02d}.{m.group('f')}", []
        short_sec = list(SHORT_SEC_RE.finditer(text or ""))
        if short_sec:
            m = short_sec[0]
            return f"0:{int(m.group('s')):02d}.{m.group('f')}", []
        return None, ["time_missing"]

    def score(m: re.Match) -> int:
        start = m.start()
        # Compare to surrounding context: prefer values attached to '-' or '=' or near end,
        # deprioritize values inside parentheses (often reference/human times).
        prefix = text[max(0, start - 8) : start]
        s = 0
        if any(ch in prefix for ch in "-=｜|"):
            s += 4
        if any(ch in prefix for ch in "([【（"):
            s -= 3
        if "人类" in prefix:
            s -= 5
        s += min(start / max(len(text), 1), 1) * 2
        # Prefer 3-decimal precision when multiple candidates exist.
        if len(m.group("f")) == 3:
            s += 1
        return s

    unique = sorted({f"{m.group('m')}:{int(m.group('s')):02d}.{m.group('f')}" for m in matches})
    chosen = max(matches, key=score)
    value = f"{int(chosen.group('m'))}:{int(chosen.group('s')):02d}.{chosen.group('f')}"
    if len(unique) > 1:
        warnings.append("time_ambiguous")
    # Seconds >= 60 is probably not a race time (e.g. a clip duration).
    if int(chosen.group("s")) >= 60:
        warnings.append("time_suspicious")
    return value, warnings


def extract_track(text: str, tracks: dict[str, tuple[str, str]]) -> tuple[str | None, str | None, list[str]]:
    c = compact(REVERSE_TAG_RE.sub("反向", text))
    hits = [(len(key), key, value) for key, value in tracks.items() if key and key in c]
    if not hits:
        return None, None, ["track_unknown"]
    # Longest alias wins; ties broken by deterministic key order.
    hits.sort(key=lambda x: (-x[0], x[1]))
    _, best_key, (group, full) = hits[0]
    warnings = []
    # Ignore shorter aliases entirely contained in the winning match (e.g. "公路" in "高速公路").
    remaining = {(g, t) for _, key, (g, t) in hits if key not in best_key}
    if len({t for _, t in remaining}) > 1:
        warnings.append("track_ambiguous")
    # Reverse-layout tracks form their own category, named "反向 <track>".
    if "反向" in c and "反向" not in best_key:
        group = "反向"
        full = f"反向 {full}"
    return group, full, warnings


def extract_track_tags(text: str, tracks: dict[str, tuple[str, str]]) -> list[str] | None:
    """Coexisting category tags for reverse-layout tracks (e.g. 反向 + 沙漠)."""
    c = compact(REVERSE_TAG_RE.sub("反向", text))
    if "反向" not in c:
        return None
    _, full, _ = extract_track(text, tracks)
    if not full:
        return ["反向"]
    base = full[len("反向 ") :] if full.startswith("反向 ") else full
    entry = tracks.get(compact(base))
    base_group = (entry[0] if entry and entry[0] != "反向" else None) or (
        base.split(" ", 1)[0] if " " in base else None
    )
    return ["反向", base_group] if base_group and base_group != "反向" else ["反向"]


def extract_kart(text: str, karts: dict[str, str]) -> tuple[str | None, list[str]]:
    c = compact(text).lower()
    hits = [(len(key), key, value) for key, value in karts.items() if key and key in c]
    if not hits:
        return None, ["kart_unknown"]
    hits.sort(key=lambda x: (-x[0], x[1]))
    return hits[0][2], []


def extract_setup(text: str, kart: str | None, description: str | None = None) -> str | None:
    c = compact(text).lower()
    d = compact(description or "").lower()
    parts: list[str] = []
    if any(k in compact(text) for k in ("拟人", "类人")) or (
        description and PERSONIFIED_DESC_RE.search(compact(description))
    ):
        parts.append("拟人")
    no_pet = any(k in c + d for k in ("无鸟", "无宠", "无飞宠"))
    if "无改" in c + d or "无改装" in c + d:
        parts.append("无改、无飞宠" if no_pet else "无改")
    elif "全红满级" in c:
        parts.append("全红满级部件")
    if any(k in c for k in ("无撞", "无碰撞", "0撞击", "0撞墙", "零碰撞", "零碰墙", "0碰墙")):
        parts.append("AI 无撞")
    if "禁link" in c or "禁无缝" in c:
        parts.append("禁LINK、禁无缝")
    if "控分" in c:
        parts.append("控分")
    if "复古" in c:
        parts.append("复古")
    if "人限标准" in c:
        parts.append("人限标准")
    elif "无限制" in c:
        parts.append("无限制")
    if "tas" in c:
        parts.append("TAS优化")
    if kart and "fxt-r" in kart.lower():
        parts.append("非官方车 FXT-R（争议）")
    return "；".join(parts) if parts else None


def parse_title(
    title: str,
    *,
    video_url: str | None = None,
    published_at: str | None = None,
    author: str | None = None,
    author_url: str | None = None,
    description: str | None = None,
) -> Parsed:
    tracks, karts = build_vocab()
    warnings: list[str] = []

    record_time, time_warnings = extract_time(title)
    warnings.extend(time_warnings)
    group, track, track_warnings = extract_track(title, tracks)
    warnings.extend(track_warnings)
    kart, kart_warnings = extract_kart(title, karts)
    warnings.extend(kart_warnings)
    setup = extract_setup(title, kart, description)
    group = store.effective_group({"group": group, "kart": kart})
    tags = extract_track_tags(title, tracks)

    rec = {
        "group": group,
        "track": track,
        "record": record_time,
        "kart": kart,
        "setup": setup,
        "publishedAt": published_at,
        "author": author,
        "authorUrl": author_url,
        "videoUrl": video_url,
    }
    if tags:
        rec["tags"] = tags
    return Parsed(record=rec, warnings=warnings, title=title)


def fetch_bili_meta(bvid: str, timeout: float = 12.0) -> dict:
    """Fetch title/date/UP from the public Bilibili video page (no API auth)."""
    url = f"https://www.bilibili.com/video/{bvid}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        html = resp.read().decode("utf-8", "ignore")

    meta: dict = {"videoUrl": url}

    # Prefer the embedded __INITIAL_STATE__ JSON when present.
    m = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\});?\s*</script>", html, re.S)
    if m:
        try:
            state = json.loads(m.group(1))
            vd = (state.get("videoData") or {})
            owner = (vd.get("owner") or {})
            meta["title"] = vd.get("title")
            pubdate = vd.get("pubdate")
            if pubdate:
                import datetime

                tz = datetime.timezone(datetime.timedelta(hours=8))
                dt = datetime.datetime.fromtimestamp(int(pubdate), tz)
                meta["publishedAt"] = dt.strftime("%Y-%m-%d %H:%M")
            if owner.get("name"):
                meta["author"] = owner["name"]
            if owner.get("mid"):
                meta["authorUrl"] = f"https://space.bilibili.com/{owner['mid']}"
            return meta
        except Exception:
            pass

    m = re.search(r"<title>(.*?)</title>", html, re.S)
    if m:
        title = m.group(1).strip()
        meta["title"] = re.sub(r"_哔哩哔哩_bilibili$", "", title)
    m = re.search(r"(20\d{2}-\d{2}-\d{2})\s+\d{2}:\d{2}:\d{2}", html)
    if m:
        meta["publishedAt"] = m.group(1)
    m = re.search(r'"name"\s*:\s*"([^"]+)".*?"mid"\s*:\s*(\d+)', html)
    if m:
        meta["author"] = m.group(1)
        meta["authorUrl"] = f"https://space.bilibili.com/{m.group(2)}"
    return meta


def main() -> int:
    ap = argparse.ArgumentParser(description="Parse PopKart AI video titles into record rows.")
    ap.add_argument("--title", help="Video title text")
    ap.add_argument("--bv", help="BV id; fetch title/date/UP from the Bilibili video page")
    ap.add_argument("--stdin", action="store_true", help="Read one title per line from stdin (preview only)")
    ap.add_argument("--video-url")
    ap.add_argument("--published-at")
    ap.add_argument("--author")
    ap.add_argument("--author-url")
    ap.add_argument("--apply", action="store_true", help="Write clean results into data/records*.json")
    ap.add_argument("--force", action="store_true", help="Apply even when warnings need review")
    ap.add_argument("--updated-at", help="Override updatedAt (ISO 8601)")
    args = ap.parse_args()

    if args.stdin:
        results = []
        for line in sys.stdin:
            title = line.strip()
            if title:
                results.append(parse_title(title).to_dict())
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    meta: dict = {}
    if args.bv:
        try:
            meta = fetch_bili_meta(args.bv)
        except Exception as exc:
            raise SystemExit(f"failed to fetch BV metadata ({exc}); pass --title instead")
        if not meta.get("title"):
            raise SystemExit("BV page did not contain a title; pass --title instead")

    title = args.title or meta.get("title")
    if not title:
        raise SystemExit("provide --title, --bv, or --stdin")

    video_url = args.video_url or meta.get("videoUrl")
    if not video_url and (m := BV_RE.search(title)):
        video_url = f"https://www.bilibili.com/video/{m.group(0)}/"

    parsed = parse_title(
        title,
        video_url=video_url,
        published_at=args.published_at or meta.get("publishedAt"),
        author=args.author or meta.get("author"),
        author_url=args.author_url or meta.get("authorUrl"),
        description=meta.get("description"),
    )

    if args.apply:
        if not parsed.clean and not args.force:
            print(json.dumps(parsed.to_dict(), ensure_ascii=False, indent=2))
            raise SystemExit("refusing to apply: warnings need review (use --force to override)")
        result = store.upsert(parsed.record, args.updated_at)
        print(f"{result['action']}: {result['track']} / {result['record']} / {result['author']}")
        print(f"all={result['all']} best={result['best']}")
        if parsed.warnings:
            print("warnings:", ", ".join(parsed.warnings), file=sys.stderr)
    else:
        print(json.dumps(parsed.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
