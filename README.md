# popkart-ai-record

一个用于展示 B 站「跑跑卡丁车 AI 记录」排行榜的静态站点（GitHub Pages）。

> 当前数据由 AI 整理自 B 站公开视频，可能存在识别或录入错误；如有出入请以原视频为准。

## 功能

- 赛道记录排行榜：主题分组、赛道名（补全）、最佳记录、车型、改装、发布时间、发布 UP 主、视频链接
- 数据刷新历史：展示每次数据更新的时间与摘要
- 语言切换：右上角可切换语言（当前支持简体中文；韩语已预留 i18n 接口，暂不可用）

## 目录结构

```text
.
├── index.html          # 页面入口
├── styles.css          # 样式
├── app.js              # 渲染逻辑与 i18n
├── i18n/
│   ├── zh-CN.js        # 简体中文（默认，已启用）
│   └── ko.js           # 韩语（已预留，暂不可用）
└── data/
    ├── records.json    # 排行榜数据
    └── history.json    # 刷新历史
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
      "setup": "改装/条件（可选，缺失时显示 —）",
      "publishedAt": "2026-12-10",
      "author": "UP主名称",
      "authorUrl": "https://space.bilibili.com/<uid>",
      "videoUrl": "https://www.bilibili.com/video/<bvid>"
    }
  ]
}
```

- `updatedAt`：本次数据刷新时间（ISO 8601，带时区）。
- `records`：按展示顺序排列（当前按主题分组、组内按发布时间倒序）；每条赛道一条最佳记录。
- `group`：赛道主题/分组（用于分组展示）。
- `kart` / `setup` / `authorUrl` / `videoUrl` 可省略或为 `null`（页面显示 `—`）。

### `data/history.json`

```json
{
  "history": [
    {
      "time": "2026-12-17T12:00:00+08:00",
      "summary": "刷新榜单",
      "detail": "新增 3 条记录，更新 1 条记录。"
    }
  ]
}
```

- `history` 按时间倒序排列（最新在前）。
- `detail` 可省略。

## 数据说明

- 数据来源：Bilibili 公开视频（含 UP 主 UID 217098121、5097671、384003045、452128900 等）。
- 当前榜单数据由 AI 辅助整理，可能存在识别/录入错误，请以原视频为准。
- 参考整理来源：[AnxietyYoungPoet/AI-Human-KartRider-Records](https://github.com/AnxietyYoungPoet/AI-Human-KartRider-Records)。

## i18n 接口

- 每个语言文件向 `window.I18N.locales[code]` 注册：
  - `meta.code` / `meta.name` / `meta.available`
  - `messages`：键值对（与页面中的 `data-i18n` 键对应）
- 新增语言步骤：
  1. 新建 `i18n/<code>.js` 并注册 locale；
  2. 在 `index.html` 中引入该脚本（位于 `app.js` 之前）；
  3. 在语言选择器中添加 `<option>`；
  4. 将 `meta.available` 设为 `true` 后即可启用。

> 韩语（`ko`）翻译与文件已预留，但 `meta.available` 为 `false`，UI 中也保持禁用状态。

## 本地预览

由于页面通过 `fetch` 读取 JSON 数据，请使用本地静态服务器预览（不要直接双击 `index.html` 用 `file://` 打开）：

```bash
python3 -m http.server 8000
# 然后访问 http://localhost:8000
```

## 部署

仓库开启 GitHub Pages，选择默认分支根目录（`/`）作为发布源即可。
