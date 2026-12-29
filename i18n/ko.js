/**
 * Korean (ko) locale (machine-translated / 机翻).
 */
(function () {
  window.I18N = window.I18N || {};
  window.I18N.locales = window.I18N.locales || {};

  window.I18N.locales["ko"] = {
    meta: {
      code: "ko",
      name: "한국어",
      available: true
    },
    messages: {
      "brand.eyebrow": "PopKart AI Records",
      "brand.title": "카트라이더 AI 기록 랭킹",

      "lang.label": "언어",
      "lang.note": "한국어는 기계 번역입니다. 참고용으로만 이용해 주세요.",
      "lang.unavailable": "이 언어는 사용할 수 없습니다",

      "theme.label": "테마",
      "theme.light": "밝게",
      "theme.dark": "어둡게",
      "theme.system": "시스템 설정",

      "intro.text": "최근 Bilibili에서 UP주가 공개한 카트라이더 AI 기록을 모아 트랙별 최고 기록을 보여줍니다.",
      "intro.notice": "현재 데이터는 AI가 Bilibili 공개 영상을 바탕으로 정리한 것으로, 인식 또는 입력 오류가 있을 수 있습니다. 차이가 있으면 원본 영상을 기준으로 해 주세요.",

      "meta.updated": "데이터 업데이트 (베이징 시간)",
      "meta.source": "데이터 출처",
      "meta.unknown": "데이터 없음",

      "leaderboard.eyebrow": "LEADERBOARD",
      "leaderboard.title": "트랙 기록 랭킹",
      "leaderboard.desc": "각 트랙별로 현재 수집된 최고 기록을 표시합니다.",
      "leaderboard.count": "개 기록",

      "nav.allRecords": "전체 기록 보기 (이전 기록 포함)",
      "nav.leaderboard": "랭킹으로 돌아가기",
      "nav.ups": "추적 중인 UP주",

      "filter.group": "테마 필터",
      "filter.allGroups": "전체 테마",
      "filter.track": "트랙 필터",
      "filter.allTracks": "전체 트랙",
      "filter.sort": "정렬",
      "filter.sortNewest": "게시 시간 (최신순)",
      "filter.sortOldest": "게시 시간 (오래된순)",
      "filter.sortTheme": "테마 / 트랙",

      "all.eyebrow": "ALL RECORDS",
      "all.title": "카트라이더 AI 기록 전체 목록",
      "all.desc": "일반·종이상자 차량·인간형 주법 기록을 모두 포함하며, 경신 여부는 같은 분류 안에서만 판정합니다.",
      "all.intro": "수집된 모든 AI 기록(종이상자 차량·인간형 주법 포함)을 표시합니다. 더 빠른 기록에 의해 경신된 이전 기록도 포함됩니다. 종이상자 차량이나 인간형 주법 기록만 더 빠르고 같은 분류의 더 빠른 기록이 없다면 여전히 현재 최고로 보며, 상태 열에 해당 분류 태그를 덧붙입니다.",

      "ups.eyebrow": "TRACKED UPs",
      "ups.title": "추적 중인 UP주 목록",
      "ups.desc": "각 UP주별 수집 영상 수와 데이터베이스 기록 수를 표시합니다.",
      "ups.intro": "이 사이트는 아래 Bilibili UP주들의 투고를 추적해 AI 기록 DB를 갱신합니다.",
      "ups.count": "명의 UP주",
      "ups.col.name": "UP주",
      "ups.col.uid": "UID",
      "ups.col.records": "수록 기록",
      "ups.col.best": "최고 기록",
      "ups.col.videos": "수집 영상",
      "ups.col.fetchedAt": "최근 수집 (베이징 시간)",
      "ups.col.space": "Bilibili 공간",

      "aux.tablist": "기록 분류",
      "tabs.main": "메인 순위",
      "tabs.all": "전체 기록",
      "tabs.special": "종이상자 차량",
      "tabs.personified": "인간형 주법",
      "special.eyebrow": "SPECIAL",
      "special.title": "종이상자 차량 기록",
      "special.desc": "만우절 특수 차량으로, 일반 트랙 랭킹과 분리해 표시합니다.",

      "personified.eyebrow": "PERSONIFIED",
      "personified.title": "인간형 주법 기록",
      "personified.desc": "인간형 주법(조작 제한) 기록을 별도로 표시하며, 일반 트랙 랭킹에는 포함하지 않습니다.",

      "table.index": "#",
      "table.group": "테마",
      "table.track": "트랙 이름",
      "track.originalName": "중국어 원명 (한국어 대응명 없음)",
      "table.record": "최고 기록",
      "table.recordAll": "기록",
      "table.status": "상태",
      "table.kart": "차량",
      "table.setup": "속성",
      "table.publishedAt": "게시 시간 (베이징 시간)",
      "table.author": "UP주",
      "table.video": "영상 링크",
      "table.loading": "기록을 불러오는 중…",
      "table.emptyTitle": "기록 없음",
      "table.emptyDesc": "데이터가 갱신되면 여기에 표시됩니다.",
      "table.errorTitle": "기록을 불러오지 못했습니다",
      "table.errorDesc": "데이터 파일이 있는지 확인하거나 나중에 다시 시도해 주세요.",

      "history.eyebrow": "REFRESH HISTORY",
      "history.title": "데이터 갱신 이력",
      "history.desc": "데이터가 갱신된 시간과 변경 요약을 기록합니다.",
      "history.loading": "갱신 이력을 불러오는 중…",
      "history.emptyTitle": "갱신 이력 없음",
      "history.emptyDesc": "첫 갱신 후 여기에 이력이 표시됩니다.",
      "history.errorTitle": "갱신 이력을 불러오지 못했습니다",
      "history.errorDesc": "데이터 파일이 있는지 확인하거나 나중에 다시 시도해 주세요.",

      "status.best": "현재 최고",
      "status.superseded": "경신됨",
      "status.unofficial": "비공식 차량",
      "status.unofficialHint": "비공식 차량 FXT-R(논란)으로 현재 최고 및 경신 집계에서 제외됨",
      "status.fasterHint": "해당 분류의 더 빠른 기록이 있으나 같은 분류 경신으로 계산되지 않음",

      "video.open": "영상 보기",
      "video.missing": "—",

      "footer.made": "데이터는 Bilibili 공개 영상을 기반으로 정리한 것입니다.",
      "footer.repo": "GitHub 저장소"
    }
  };
})();
