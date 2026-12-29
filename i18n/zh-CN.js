/**
 * Simplified Chinese (zh-CN) locale.
 * This is the default locale.
 */
(function () {
  window.I18N = window.I18N || {};
  window.I18N.locales = window.I18N.locales || {};

  window.I18N.locales["zh-CN"] = {
    meta: {
      code: "zh-CN",
      name: "简体中文",
      available: true
    },
    messages: {
      "brand.eyebrow": "PopKart AI Records",
      "brand.title": "跑跑卡丁车 AI 记录排行榜",

      "lang.label": "语言",
      "lang.note": "韩语为机翻，仅供参考。",
      "lang.unavailable": "该语言暂不可用",

      "theme.label": "外观",
      "theme.light": "浅色",
      "theme.dark": "深色",
      "theme.system": "跟随系统",

      "intro.text": "收录近期 B 站 UP 主发布的跑跑卡丁车 AI 记录，按赛道展示当前最佳成绩。",
      "intro.notice": "当前数据由 AI 整理自 B 站公开视频，可能存在识别或录入错误；如有出入请以原视频为准。",

      "meta.updated": "数据更新于",
      "meta.source": "数据来源",
      "meta.unknown": "暂无数据",

      "leaderboard.eyebrow": "LEADERBOARD",
      "leaderboard.title": "赛道记录排行榜",
      "leaderboard.desc": "每条赛道展示当前收录的最佳记录。",
      "leaderboard.count": "条记录",

      "nav.allRecords": "查看总表（含已超越记录）",
      "nav.leaderboard": "返回排行榜",
      "nav.ups": "已跟踪 UP 主",

      "filter.group": "主题筛选",
      "filter.allGroups": "全部主题",
      "filter.track": "赛道筛选",
      "filter.allTracks": "全部赛道",
      "filter.sort": "排序",
      "filter.sortNewest": "发布时间（最新优先）",
      "filter.sortOldest": "发布时间（最早优先）",
      "filter.sortTheme": "主题 / 赛道",

      "all.eyebrow": "ALL RECORDS",
      "all.title": "跑跑卡丁车 AI 记录总表",
      "all.desc": "包含常规、纸箱车与拟人记录；是否超越仅在同类成绩间判定。",
      "all.intro": "这里列出收录到的全部 AI 记录（含纸箱车与拟人），包括已被更快成绩超越的历史记录。若仅被纸箱车或拟人成绩超过而无同类更快成绩，仍视为当前最佳，并在状态列附加类别标签。",

      "ups.eyebrow": "TRACKED UPs",
      "ups.title": "已跟踪 UP 主列表",
      "ups.desc": "展示每位 UP 主已采集的视频数与在库记录数。",
      "ups.intro": "本站跟踪以下 B 站 UP 主的投稿，用于批量更新 AI 记录数据库。",
      "ups.count": "位 UP 主",
      "ups.col.name": "UP 主",
      "ups.col.uid": "UID",
      "ups.col.records": "收录记录",
      "ups.col.best": "最佳记录",
      "ups.col.videos": "已采集视频",
      "ups.col.fetchedAt": "最近采集",
      "ups.col.space": "B站空间",

      "aux.tablist": "记录分类",
      "tabs.main": "主榜",
      "tabs.all": "总表",
      "tabs.special": "纸箱车",
      "tabs.personified": "拟人",
      "special.eyebrow": "SPECIAL",
      "special.title": "纸箱车记录",
      "special.desc": "愚人节特殊车辆，单独列出，不计入常规赛道榜单。",

      "personified.eyebrow": "PERSONIFIED",
      "personified.title": "拟人记录",
      "personified.desc": "拟人跑法（限制手速/操作）成绩单独列出，不计入常规赛道榜单。",

      "table.index": "#",
      "table.group": "主题",
      "table.track": "赛道名",
      "track.originalName": "中文原名",
      "table.record": "最佳记录",
      "table.recordAll": "记录",
      "table.status": "状态",
      "table.kart": "车型",
      "table.setup": "属性",
      "table.publishedAt": "发布时间",
      "table.author": "发布 UP 主",
      "table.video": "视频链接",
      "table.loading": "正在加载记录…",
      "table.emptyTitle": "暂无记录",
      "table.emptyDesc": "数据刷新后会在这里显示。",
      "table.errorTitle": "记录加载失败",
      "table.errorDesc": "请检查数据文件是否存在，或稍后重试。",

      "history.eyebrow": "REFRESH HISTORY",
      "history.title": "数据刷新历史",
      "history.desc": "记录每次数据更新的时间与变更摘要。",
      "history.loading": "正在加载刷新历史…",
      "history.emptyTitle": "暂无刷新记录",
      "history.emptyDesc": "首次刷新后会在这里显示历史。",
      "history.errorTitle": "刷新历史加载失败",
      "history.errorDesc": "请检查数据文件是否存在，或稍后重试。",

      "status.best": "当前最佳",
      "status.superseded": "已超越",
      "status.unofficial": "非官方车",
      "status.unofficialHint": "非官方车FXT-R（争议），不计入当前最佳与超越",
      "status.fasterHint": "另有更快的该类别成绩，但不计入同类超越",

      "video.open": "观看视频",
      "video.missing": "—",

      "footer.made": "数据来自 Bilibili 公开视频，本站仅做整理展示。",
      "footer.repo": "GitHub 仓库"
    }
  };
})();
