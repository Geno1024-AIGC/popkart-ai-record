# popkart-ai-record

一个用于展示 B 站「跑跑卡丁车 AI 记录」排行榜的静态站点（GitHub Pages）。

> 当前数据由 AI 整理自 B 站公开视频，可能存在识别或录入错误；如有出入请以原视频为准。

## 功能

- 赛道记录排行榜（`index.html`）：按主题分组展示每条赛道当前最佳 AI 记录
- 总表页面（`all.html`）：不分 Tab，单表列出常规、纸箱车与拟人全部记录（含已被超越的历史记录），支持按主题、按赛道筛选及排序；「是否超越」仅在同类成绩间判定，若仅被纸箱车或拟人超越而无同类更快成绩仍显示「当前最佳」，并在状态列附加「纸箱车 / 拟人」标签；等离子 FXT-R 等非官方车标记「非官方车」，不计入当前最佳与超越
- 排行榜页面（`index.html`）：主榜 / 纸箱车 / 拟人合成一个 Tab 组切换（默认主榜，记住上次选择，支持左右方向键）；纸箱车与拟人各自独立成表，不与常规赛道主表混排
- 发布时间精确到分（北京时间，如 `2026-12-27 15:55`）；表格默认按发布时间倒序（最新优先）排列，可切换为正序或主题 / 赛道顺序
- 已跟踪 UP 主列表（`ups.html`）：展示被批量采集的 UP 主、UID、在库记录/最佳数、已采集视频数与最近采集时间
- 语言切换：右上角可切换简体中文与韩语（韩语为机翻，仅供参考）
- 外观切换：右上角可选浅色 / 深色 / 跟随系统（默认跟随系统，记住上次选择，系统主题变化时自动跟随）

## 目录结构

```text
.
├── index.html          # 排行榜（每赛道最佳记录）
├── all.html            # 总表（含已超越记录）
├── ups.html            # 已跟踪 UP 主列表
├── styles.css          # 样式
├── app.js              # 渲染逻辑与 i18n
├── i18n/
│   ├── zh-CN.js        # 简体中文（默认，已启用）
│   ├── ko.js           # 韩语（机翻，仅供参考）
│   └── ko-tracks.js    # 韩语赛道/主题官方译名（来自 Wiki 多语种对照表）
└── data/
    ├── records.json     # 排行榜数据（每赛道最佳，不含纸箱车/拟人）
    ├── records-all.json # 总表数据（含已超越记录，不含纸箱车/拟人）
    ├── cardboard.json   # 纸箱车单独表（含 isBest）
    ├── personified.json # 拟人跑法单独表（含 isBest）
    └── ups.json         # 已跟踪 UP 主列表（由 scripts/build_ups.py 生成）
```

## 更新数据

### `data/records.json`

```json
{
  "updatedAt": "2026-12-17T12:00:00+08:00",
  "records": [
    {
      "group": "城镇",
      "track": "城镇 高速公路",
      "record": "1:23.456",
      "kart": "车型（可选，缺失时显示 —）",
      "setup": "属性（可选，缺失时显示 —）",
      "publishedAt": "2026-12-10 18:30",
      "author": "UP主名称",
      "authorUrl": "https://space.bilibili.com/<uid>",
      "videoUrl": "https://www.bilibili.com/video/<bvid>"
    }
  ]
}
```

- `updatedAt`：本次数据刷新时间（ISO 8601，带时区）。
- `records`：数据文件按主题分组、组内按成绩排序；页面默认按 `publishedAt` 倒序（最新优先）展示，可切换排序方式。每条赛道一条最佳记录。
- `group`：赛道主题/分组（用于分组展示）。
- `tags`：可选共存标签（如反向赛道 `["反向", "沙漠"]`），筛选时任一标签命中即可搜到，表格同时显示两个标签。
- `kart` / `setup` / `authorUrl` / `videoUrl` 可省略或为 `null`（页面显示 `—`）。

### `data/records-all.json`

结构与 `records.json` 相同，但包含全部收录记录（含已被超越的记录），并额外带 `isBest` 字段用于标记当前最佳；非官方车（如等离子 FXT-R）的 `isBest` 恒为 `false`，不占用最佳/超越。

### 手动录入接口

```bash
python3 scripts/upsert_record.py \
  --group 矿山 --track "矿山 曲折滑坡" --record 1:00.06 \
  --kart "低音炮 V1" --setup "无改" \
  --published-at 2026-12-27 --author "腹黑的轩轩" \
  --author-url https://space.bilibili.com/2503223 \
  --video-url https://www.bilibili.com/video/BV16D2LzjESa/
```

按 `videoUrl` 去重，自动重算 `isBest` 并重建 `data/records.json`；纸箱车记录自动写入 `data/cardboard.json`，`拟人` 属性记录自动写入 `data/personified.json`，均不进入主表。也支持 `--json '{...}'`。

### 自动解析视频标题

`scripts/parse_title.py` 用纯规则（无需 LLM / 联网）从标题中提取赛道、成绩、车型和属性（改装条件、`拟人`、`TAS优化` 等），并标记需要人工复核的项：

```bash
# 预览解析结果（JSON，含 warnings / clean）
python3 scripts/parse_title.py --title '[跑跑卡丁车] 矿山曲折滑坡-AI-低音炮V1无改-1.00.06'

# 直接解析一个 BV（从 B 站视频页读取标题、发布日期、UP 主）并写入数据
python3 scripts/parse_title.py --bv BV16D2LzjESa --apply

# 批量预览多行标题
python3 scripts/parse_title.py --stdin < titles.txt

# 跑规则单测
python3 -m unittest scripts/test_parse_title.py
```

- 成绩时间支持 `1:00.06`、`1:33:39`、`1.00.06`、`1分33秒39` 等写法，统一归一为 `m:ss.xx`。
- 赛道/车型词表从 `data/records-all.json` 自动生成，并附常见别名（`城高`/`成高`、`FXT-R`、`低音炮V1` 等）；新赛道/车型写入数据后即自动可用。
- 自动标注 `拟人`（标题含「拟人 / 类人」，或简介明确写「拟人跑法 / 拟人驾驶 / 拟人档」；仅提到「拟人训练」不算）、`非官方车 FXT-R（争议）`、`TAS优化` 等属性。
- 反向赛道同时带 `反向` 与原主题两个标签（如 `反向 沙漠 旋转工地` → `["反向", "沙漠"]`），两个主题筛选都能搜到。
- `纸箱车` 为愚人节特殊车辆，不往属性里追加额外说明，写入 `data/cardboard.json` 并在页面单独成表，不与常规赛道主表混排（该表内仍按成绩保留自己的最佳）。
- `拟人` 跑法记录（标题含「拟人 / 类人」，或简介明确声明拟人跑法；「在搞拟人训练」等泛泛提及不算）写入 `data/personified.json` 并在页面单独成表，不计入常规赛道榜单。
- 解析不出时间/赛道、出现多个候选成绩时 `clean=false`，`--apply` 会拒绝写入，除非显式加 `--force`。
- 标题里没有的信息（如属性条件）保持 `null`，页面显示 `—`；`--bv` 依赖能访问 `www.bilibili.com` 的网络环境。

### CDP 采集 UP 主视频标题

`scripts/cdp_bili_titles.py` 用纯标准库实现的最小 CDP 客户端启动本机 Chromium，在页面上下文里请求 B 站搜索接口并按 UP 的 `mid` 过滤，采集视频标题，无需安装 Playwright：

```bash
# 自动启动无头 Chromium，采集该 UP 的投稿标题并解析预览
python3 scripts/cdp_bili_titles.py --uid 2503223 --parse

# 复用已登录的本机 Chrome（先以 --remote-debugging-port=9222 启动）
python3 scripts/cdp_bili_titles.py --uid 2503223 --cdp-port 9222

# 保存结果到 data/raw/bili-<uid>.json（已 gitignore）
python3 scripts/cdp_bili_titles.py --uid 2503223 --max-pages 2

# 批量采集当前 DB / data/raw 涉及的全部 UP 主（共用一个浏览器会话）
python3 scripts/cdp_bili_titles.py --all-recorded --max-pages 4
```

- 默认慢速：翻页间随机等待 3–7 秒，建议手动运行、`--max-pages` 保持较小。
- 直接请求 `space` 的 `arc/search` 接口在部分 IP 会返回 `412`；本脚本改为在页面内调用搜索接口并按 `mid` 过滤，成功率更高。
- 如果仍被限流或要求登录，用 `--cdp-port 9222` 接上自己的已登录 Chrome 即可；`--headful` 可显示窗口，`--user-data-dir .chrome-profile` 可持久化配置（不要提交）。
- 跟踪中的 UP 主 UID 从 `data/ups.json`、`data/raw/bili-*.json` 与 DB 文件汇总（`recorded_uids()`）。

### 给一个 BV 号：解析 + 检查 UP 是否已收录 + 新 UP 批量补全

`scripts/ingest_bv.py` 复用同一套 CDP 会话：

```bash
# 只预览：解析该 BV，并判断 UP 是否已在库
python3 scripts/ingest_bv.py --bv BV16D2LzjESa

# 写入该 BV；若是新 UP，顺带采集其历史投稿并列出可批量入库的候选
python3 scripts/ingest_bv.py --bv BV1abCJzTEqc --apply --batch

# 确认后把新 UP 的候选成绩批量写入（也支持直接对已存在的 raw 缓存执行）
python3 scripts/ingest_bv.py --bv BV1abCJzTEqc --apply --batch --batch-apply
```

- BV 元数据走页面内 `x/web-interface/view` 接口，可拿到标题、简介、发布日期与 UP 的 `mid`（比直接抓视频页的 `__INITIAL_STATE__` 更稳）。
- 若 UP 已在库，只处理该 BV；若不在库，`--batch` 把历史投稿存到 `data/raw/bili-<uid>.json` 并预览候选，`--batch-apply` 才落库。
- 「倒跑」特技与人类练习系列会自动排除；「反向」是独立赛道类别（`反向 <赛道>`，正常收录），纸箱车（本身靠倒跑）与「滑滑卡丁车」这种 UP 自嘲标题前缀也不受影响。
- `--batch` 采到新 UP 的历史后会自动刷新 `data/ups.json`，新 UP 即出现在「已跟踪 UP 主列表」中。

### 每小时全站发现（`scripts/hourly_discover.py`）

按发布时间搜索全站「跑跑卡丁车 AI / 跑跑卡丁车AI / AI 记录 / 拟人 / 纸箱车」，并补充「低音炮 / 疾影 / 高速公路 / 计时赛 / 合金E2」等车型/赛道关键词（B 站搜索只匹配标题，可覆盖 AI 仅写在简介里的视频）；沿用现行 AI 成绩解析与排除规则（含多车对抗赛排除），把新成绩写入对应 `data/raw/bili-<uid>.json`（新 UP 自动批量采集投稿历史），重建 DB 并自动提交推送；默认仅预览：

```bash
python3 scripts/hourly_discover.py                    # 预览（不写入）
python3 scripts/hourly_discover.py --write --push      # 入库并推送（定时任务使用）
```

- 对 `AI_CHANNEL_UIDS` 中的已知 AI 频道（云霄9653、腹黑的轩轩、半时方糖）额外按 UP 主名刷新最近投稿，覆盖标题与简介均无「AI」字样、但可凭频道口径/人工复核确认的 AI 成绩。
- 定时任务每小时运行一次（`--max-pages 2 --lookback-hours 6`），只处理近 6 小时内新发布且未在库中的 AI 成绩；即使没有新成绩也会刷新 `updatedAt` 并推送，页面「数据更新于」显示北京时间 `YYYY-MM-DD HH:mm`（韩语界面标注「베이징 시간」）。

### 已跟踪 UP 主列表（`data/ups.json`）

`scripts/build_ups.py` 从 `data/raw/bili-<uid>.json` 与 DB 文件汇总 UP 主名单、收录记录数、最佳记录数、已采集视频数与最近采集时间；`rebuild_db_from_raw.py --write` 和 `ingest_bv.py --batch` 也会自动刷新它：

```bash
python3 scripts/build_ups.py           # 预览
python3 scripts/build_ups.py --write   # 写入 data/ups.json
```

### 从采集结果重建数据库

`scripts/rebuild_db_from_raw.py` 只以 `data/raw/bili-<uid>.json` 为数据源，完全重建 `data/records-all.json`、`data/records.json` 和 `data/cardboard.json`，不再混入人工录入或第三方 GitHub 索引：

```bash
# 默认 dry-run：输出采集量、排除原因、旧 DB 覆盖/丢失审计
python3 scripts/rebuild_db_from_raw.py

# 确认无误后写入
python3 scripts/rebuild_db_from_raw.py --write
```

- 仅保留 AI/TAS 投稿（标题或简介含 AI 标记，或已知 AI 记录 UP 的成绩标题）；排除人类集气/练车、反向/倒跑、滑滑卡丁车、多车对抗赛、多图合辑与赛道无法确认的视频。
- `[人类 ...]` 括号里的时间仅作参考，不会被当作 AI 成绩。
- 赛道/车型短名或标题缺失字段时，仅采用该视频标题/简介可佐证的 `OVERRIDES` 补全；其余保持 `null`（页面显示 `—`）。
- 新赛道/车型词表与主题顺序在脚本里静态维护，重建结果可重复运行且完全一致（`SPECIAL_KART_GROUPS` 负责将纸箱车等分流到 `data/cardboard.json`，主表与单独表各自按 `(group, track)` 计算最佳）。


## 数据说明

- 数据来源：Bilibili 公开视频（由 CDP 采集已跟踪 UP 主投稿标题后解析，详见 `data/records-all.json` 的 `source.references` 与 `data/ups.json`）。
- 当前榜单数据由 AI 辅助整理，可能存在识别/录入错误，请以原视频为准。

## i18n 接口

- 每个语言文件向 `window.I18N.locales[code]` 注册：
  - `meta.code` / `meta.name` / `meta.available`
  - `messages`：键值对（与页面中的 `data-i18n` 键对应）
- 新增语言步骤：
  1. 新建 `i18n/<code>.js` 并注册 locale；
  2. 在 `index.html` 中引入该脚本（位于 `app.js` 之前）；
  3. 在语言选择器中添加 `<option>`；
  4. 将 `meta.available` 设为 `true` 后即可启用。

> 韩语（`ko`）已启用，界面文案为机翻，仅供参考；如有出入请以中文文案及原视频为准。
> 赛道名与主题标签在韩语界面改用 Kartrider Wiki 多语种对照表（`kartrider.wiki.gg/zh/wiki`，由 `kartrider.fandom.com/zh/wiki` 迁移）的韩文官方名，见 `i18n/ko-tracks.js`；无对应译名的赛道保留中文原名，并在韩语界面标注「중국어 원명 (한국어 대응명 없음)」。

## 本地预览

由于页面通过 `fetch` 读取 JSON 数据，请使用本地静态服务器预览（不要直接双击 `index.html` 用 `file://` 打开）：

```bash
python3 -m http.server 8000
# 然后访问 http://localhost:8000
```

## 部署

仓库开启 GitHub Pages，选择默认分支根目录（`/`）作为发布源即可。
