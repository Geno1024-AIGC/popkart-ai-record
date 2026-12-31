/**
 * PopKart AI Records - static site app.
 *
 * Responsibilities:
 * - i18n (locale registry + DOM text replacement)
 * - Load and render leaderboard records
 * - Load and render refresh history
 *
 * i18n interface:
 * - Locales register themselves on `window.I18N.locales[code]` with:
 *     { meta: { code, name, available }, messages: { "key": "value" } }
 * - To add a new locale: create i18n/<code>.js and include it before app.js,
 *   then add an <option> in index.html (or extend the selector logic).
 * - Unavailable locales (meta.available === false) are kept visible but disabled.
 */
(function () {
  "use strict";

  var DEFAULT_LOCALE = "zh-CN";
  var STORAGE_KEY = "popkart-ai-records.locale";
  var SORT_KEY = "popkart-ai-records.sort";
  var DEFAULT_SORT = "published-desc";
  var TAB_KEY = "popkart-ai-records.tab";
  var DEFAULT_TAB = "main";
  var TAB_ORDER = ["main", "special", "personified"];
  var THEME_KEY = "popkart-ai-records.theme";
  var DEFAULT_THEME = "system";

  // ---------- i18n ----------
  window.I18N = window.I18N || {};
  window.I18N.locales = window.I18N.locales || {};

  var currentLocale = DEFAULT_LOCALE;

  function getLocales() {
    return window.I18N.locales || {};
  }

  function getLocaleDef(code) {
    return getLocales()[code] || null;
  }

  function isAvailable(code) {
    var def = getLocaleDef(code);
    return !!(def && def.meta && def.meta.available);
  }

  function resolveLocale(code) {
    if (code && isAvailable(code)) return code;
    return DEFAULT_LOCALE;
  }

  function t(key, fallback) {
    var def = getLocaleDef(currentLocale);
    if (def && def.messages && Object.prototype.hasOwnProperty.call(def.messages, key)) {
      return def.messages[key];
    }
    var base = getLocaleDef(DEFAULT_LOCALE);
    if (base && base.messages && Object.prototype.hasOwnProperty.call(base.messages, key)) {
      return base.messages[key];
    }
    return fallback !== undefined ? fallback : key;
  }

  function localizedTrack(track) {
    var key = String(track || "");
    if (currentLocale === "ko") {
      var names = (window.I18N.trackNames || {})["ko"] || {};
      if (Object.prototype.hasOwnProperty.call(names, key)) {
        return { text: names[key], isOriginal: false };
      }
      return { text: key, isOriginal: !!key };
    }
    return { text: key, isOriginal: false };
  }

  function localizedGroup(group) {
    var key = String(group || "");
    if (currentLocale === "ko") {
      var names = (window.I18N.groupNames || {})["ko"] || {};
      if (Object.prototype.hasOwnProperty.call(names, key)) return names[key];
    }
    return key;
  }

  function applyI18n() {
    var nodes = document.querySelectorAll("[data-i18n]");
    for (var i = 0; i < nodes.length; i++) {
      var node = nodes[i];
      var key = node.getAttribute("data-i18n");
      if (!key) continue;
      var value = t(key);
      if (value == null) continue;

      // Allow explicit attribute targeting via data-i18n-attr="placeholder,title".
      var attrSpec = node.getAttribute("data-i18n-attr");
      if (attrSpec) {
        var attrs = attrSpec.split(",");
        for (var j = 0; j < attrs.length; j++) {
          var attr = attrs[j].trim();
          if (attr) node.setAttribute(attr, value);
        }
      } else {
        node.textContent = value;
      }
    }

    // Update document lang
    document.documentElement.lang = currentLocale;

    // Update page title
    var page = (document.body && document.body.getAttribute("data-page")) || "leaderboard";
    var titleKey = page === "all" ? "all.title" : (page === "ups" ? "ups.title" : "brand.title");
    document.title = t(titleKey, document.title);
  }

  function syncLangSelect() {
    var select = document.getElementById("lang-select");
    if (!select) return;

    // Ensure unavailable locales are disabled (defensive; also in HTML).
    for (var i = 0; i < select.options.length; i++) {
      var opt = select.options[i];
      var def = getLocaleDef(opt.value);
      if (def && def.meta && def.meta.available === false) {
        opt.disabled = true;
      }
    }

    select.value = currentLocale;
  }

  function setLocale(code, options) {
    var opts = options || {};
    var next = resolveLocale(code);
    currentLocale = next;

    if (opts.persist !== false) {
      try {
        localStorage.setItem(STORAGE_KEY, next);
      } catch (_) {
        // ignore storage failures
      }
    }

    applyI18n();
    syncLangSelect();
  }

  function getLocale() {
    return currentLocale;
  }

  function initI18n() {
    var saved = null;
    try {
      saved = localStorage.getItem(STORAGE_KEY);
    } catch (_) {
      saved = null;
    }
    currentLocale = resolveLocale(saved || DEFAULT_LOCALE);

    var select = document.getElementById("lang-select");
    if (select) {
      select.addEventListener("change", function (e) {
        var value = e.target.value;
        if (!isAvailable(value)) {
          // Revert to current locale and keep note visible.
          syncLangSelect();
          return;
        }
        setLocale(value);
      });
    }

    applyI18n();
    syncLangSelect();
  }

  // Expose a small public API (useful for debugging / future extension).
  window.I18N.t = t;
  window.I18N.setLocale = setLocale;
  window.I18N.getLocale = getLocale;
  window.I18N.apply = applyI18n;

  // ---------- Utilities ----------
  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // All timestamps are Beijing time (UTC+8); render them as "YYYY-MM-DD HH:mm"
  // regardless of the viewer's browser timezone or locale.
  function beijingParts(d) {
    var parts = {};
    new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Shanghai",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23"
    }).formatToParts(d).forEach(function (p) { parts[p.type] = p.value; });
    return parts;
  }

  function formatDateTime(isoString) {
    if (!isoString) return t("meta.unknown", "—");
    var s = String(isoString);
    var m = s.match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
    if (m) return m[1] + " " + m[2];
    var d = new Date(s);
    if (isNaN(d.getTime())) return s;
    try {
      var p = beijingParts(d);
      return p.year + "-" + p.month + "-" + p.day + " " + p.hour + ":" + p.minute;
    } catch (_) {
      return s;
    }
  }

  function formatDate(isoString) {
    if (!isoString) return "—";
    // If it's already a plain YYYY-MM-DD, keep it tidy.
    if (/^\d{4}-\d{2}-\d{2}$/.test(isoString)) return isoString;
    var d = new Date(isoString);
    if (isNaN(d.getTime())) return String(isoString);
    try {
      var p = beijingParts(d);
      return p.year + "-" + p.month + "-" + p.day;
    } catch (_) {
      return isoString;
    }
  }

  function formatPublishedAt(value) {
    if (!value) return "—";
    var s = String(value);
    // Publish times are stored as Beijing time "YYYY-MM-DD HH:mm"; show verbatim
    // so the displayed minute does not shift with the viewer's browser timezone.
    if (/^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2})?$/.test(s)) return s.replace("T", " ");
    var d = new Date(s);
    if (isNaN(d.getTime())) return s;
    var lang = currentLocale === "ko" ? "ko-KR" : "zh-CN";
    try {
      return new Intl.DateTimeFormat(lang, {
        year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", hour12: false
      }).format(d);
    } catch (_) {
      return s;
    }
  }

  function splitDateTime(isoString) {
    if (!isoString) return { date: "—", time: "" };
    var d = new Date(isoString);
    if (isNaN(d.getTime())) return { date: String(isoString), time: "" };
    var lang = currentLocale === "ko" ? "ko-KR" : "zh-CN";
    var date = "";
    var time = "";
    try {
      date = new Intl.DateTimeFormat(lang, {
        year: "numeric",
        month: "2-digit",
        day: "2-digit"
      }).format(d);
      time = new Intl.DateTimeFormat(lang, {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false
      }).format(d);
    } catch (_) {
      var parts = d.toLocaleString().split(" ");
      date = parts[0] || "";
      time = parts.slice(1).join(" ") || "";
    }
    return { date: date, time: time };
  }

  function normalizeBiliUrl(url) {
    if (!url) return "";
    var u = String(url).trim();
    if (!u) return "";
    // Allow only http(s) links.
    if (!/^https?:\/\//i.test(u)) return "";
    return u;
  }

  function fetchJson(url) {
    return fetch(url, { cache: "no-store" }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status + " for " + url);
      return res.json();
    });
  }

  // ---------- Records ----------
  var PAGE = (document.body && document.body.getAttribute('data-page')) || 'leaderboard';
  var IS_ALL = PAGE === 'all';
  var IS_UPS = PAGE === 'ups';
  var DATA_URL = IS_UPS ? 'data/ups.json' : (IS_ALL ? 'data/records-all.json' : 'data/records.json');
  var SPECIAL_DATA_URL = 'data/cardboard.json';
  var PERSONIFIED_DATA_URL = 'data/personified.json';
  var SPECIAL_GROUP = '纸箱车';
  var PERSONIFIED_ATTR = '拟人';
  var COLSPAN = IS_UPS ? 8 : (IS_ALL ? 10 : 9);

  var recordsState = {
    loading: true,
    error: null,
    data: null,
    special: null,
    personified: null
  };

  var selectedGroup = "";
  var selectedTrack = "";
  var sortOrder = DEFAULT_SORT;
  var activeTab = DEFAULT_TAB;

  function publishKey(record) {
    var m = String((record && record.publishedAt) || "").match(
      /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/
    );
    return m ? Number(m[1] + m[2] + m[3] + (m[4] || "00") + (m[5] || "00")) : 0;
  }

  function sortRecords(rows) {
    var out = rows.slice();
    if (sortOrder === "published-desc") {
      out.sort(function (a, b) { return publishKey(b) - publishKey(a); });
    } else if (sortOrder === "published-asc") {
      out.sort(function (a, b) { return publishKey(a) - publishKey(b); });
    }
    // "theme": keep the canonical theme/track order from the data files.
    return out;
  }

  function isSpecial(record) {
    return !!(record && record.group === SPECIAL_GROUP);
  }

  function isPersonified(record) {
    return !!(record && String(record.setup || '').indexOf(PERSONIFIED_ATTR) !== -1);
  }

  // Non-official karts (e.g. 等离子 FXT-R) are listed but never take part in
  // best/supersession counting.
  function isUnofficial(record) {
    if (!record) return false;
    var kart = String(record.kart || '').toUpperCase();
    var setup = String(record.setup || '');
    return kart.indexOf('FXT') !== -1 || setup.indexOf('非官方车') !== -1;
  }

  function isSeparate(record) {
    return isSpecial(record) || isPersonified(record);
  }

  function recordClass(record) {
    if (isSpecial(record)) return "cardboard";
    if (isPersonified(record)) return "personified";
    return "normal";
  }

  function toMs(value) {
    var m = String(value || "").match(/^(\d+):(\d+(?:\.\d+)?)$/);
    if (!m) return Infinity;
    return (Number(m[1]) * 60 + parseFloat(m[2])) * 1000;
  }

  // Fastest time per (track, class) so 纸箱车 / 拟人 runs never mark normal
  // records as superseded (and vice versa).
  function buildFastestByClass(rows) {
    var map = {};
    for (var i = 0; i < rows.length; i++) {
      var track = rows[i].track;
      if (isUnofficial(rows[i])) continue;
      var cls = recordClass(rows[i]);
      var ms = toMs(rows[i].record);
      if (!track || !isFinite(ms)) continue;
      if (!map[track]) map[track] = {};
      if (map[track][cls] == null || ms < map[track][cls]) map[track][cls] = ms;
    }
    return map;
  }

  function getAllRecords() {
    var payload = recordsState.data || {};
    var list = Array.isArray(payload.records) ? payload.records : [];
    var out = [];
    if (IS_ALL) {
      // The all-records page merges normal, cardboard and personified runs into
      // one table; the status column distinguishes the latter two.
      var extra = [
        (recordsState.special || {}).records || [],
        (recordsState.personified || {}).records || []
      ];
      for (var e = 0; e < extra.length; e++) {
        for (var j = 0; j < extra[e].length; j++) out.push(extra[e][j]);
      }
      for (var k = 0; k < list.length; k++) {
        if (!isSeparate(list[k])) out.push(list[k]);
      }
      return out;
    }
    for (var i = 0; i < list.length; i++) {
      if (!isSeparate(list[i])) out.push(list[i]);
    }
    return out;
  }

  function auxRecords(payload) {
    var list = Array.isArray((payload || {}).records) ? payload.records : [];
    var out = [];
    for (var i = 0; i < list.length; i++) {
      var row = list[i];
      if (!IS_ALL && !row.isBest) continue;
      out.push(row);
    }
    return out;
  }

  function getSpecialRecords() {
    return auxRecords(recordsState.special);
  }

  function getPersonifiedRecords() {
    return auxRecords(recordsState.personified);
  }

  function recordTags(record) {
    if (!record || isSeparate(record)) return [];
    if (Array.isArray(record.tags) && record.tags.length) return record.tags;
    var g = record.group || record.theme;
    return g ? [g] : [];
  }

  function getGroups(records) {
    var seen = {};
    var groups = [];
    for (var i = 0; i < records.length; i++) {
      var tags = recordTags(records[i]);
      for (var j = 0; j < tags.length; j++) {
        var g = tags[j];
        if (!g || seen[g]) continue;
        seen[g] = true;
        groups.push(g);
      }
    }
    return groups;
  }

  function syncGroupFilter() {
    var select = document.getElementById("group-filter");
    if (!select) return;
    var records = getAllRecords();
    var groups = getGroups(records);
    var current = selectedGroup;

    // Rebuild options (keep first "all" option)
    select.innerHTML = "";
    var allOpt = document.createElement("option");
    allOpt.value = "";
    allOpt.textContent = t("filter.allGroups");
    allOpt.setAttribute("data-i18n", "filter.allGroups");
    select.appendChild(allOpt);

    for (var i = 0; i < groups.length; i++) {
      var opt = document.createElement("option");
      opt.value = groups[i];
      opt.textContent = localizedGroup(groups[i]);
      select.appendChild(opt);
    }

    // Restore selection if still present
    if (current && groups.indexOf(current) !== -1) {
      select.value = current;
      selectedGroup = current;
    } else {
      select.value = "";
      selectedGroup = "";
    }
  }

  function syncTrackFilter(records) {
    var select = document.getElementById("track-filter");
    if (!select) return;

    var seen = {};
    var tracks = [];
    for (var i = 0; i < records.length; i++) {
      var track = records[i].track;
      if (!track || seen[track]) continue;
      seen[track] = true;
      tracks.push(track);
    }

    select.innerHTML = "";
    var allOpt = document.createElement("option");
    allOpt.value = "";
    allOpt.textContent = t("filter.allTracks");
    allOpt.setAttribute("data-i18n", "filter.allTracks");
    select.appendChild(allOpt);

    for (var j = 0; j < tracks.length; j++) {
      var info = localizedTrack(tracks[j]);
      var opt = document.createElement("option");
      opt.value = tracks[j];
      opt.textContent = info.isOriginal
        ? info.text + " (" + t("track.originalName") + ")"
        : info.text;
      select.appendChild(opt);
    }

    if (selectedTrack && seen[selectedTrack]) {
      select.value = selectedTrack;
    } else {
      selectedTrack = "";
      select.value = "";
    }
  }

  function renderLoadingRow(colspan) {
    return (
      '<tr class="loading-row"><td colspan="' + colspan + '">' +
      '<div class="empty-state"><span class="spinner" aria-hidden="true"></span>' +
      '<span>' + escapeHtml(t("table.loading")) + "</span></div>" +
      "</td></tr>"
    );
  }

  function renderRecords() {
    var tbody = document.getElementById("record-tbody");
    var emptyEl = document.getElementById("table-empty");
    var errorEl = document.getElementById("table-error");
    var countEl = document.getElementById("record-count");
    var updatedEl = document.getElementById("last-updated");
    if (!tbody) return;

    var specialTbody = document.getElementById("special-tbody");
    var specialEmptyEl = document.getElementById("special-empty");
    var personifiedTbody = document.getElementById("personified-tbody");
    var personifiedEmptyEl = document.getElementById("personified-empty");

    if (recordsState.loading) {
      tbody.innerHTML = renderLoadingRow(COLSPAN);
      if (emptyEl) emptyEl.hidden = true;
      if (errorEl) errorEl.hidden = true;
      return;
    }

    if (recordsState.error) {
      tbody.innerHTML = "";
      if (emptyEl) emptyEl.hidden = true;
      if (errorEl) errorEl.hidden = false;
      if (countEl) countEl.textContent = "0";
      if (updatedEl) {
        updatedEl.textContent = t("meta.unknown");
        updatedEl.removeAttribute("datetime");
      }
      return;
    }

    var payload = recordsState.data || {};
    var records = getAllRecords();

    // Keep filter options in sync (labels/groups may change on locale or data load).
    syncGroupFilter();

    var filtered = records;
    if (selectedGroup) {
      filtered = [];
      for (var fi = 0; fi < records.length; fi++) {
        if (recordTags(records[fi]).indexOf(selectedGroup) !== -1) filtered.push(records[fi]);
      }
    }

    // Track options follow the selected theme; selecting a theme clears an
    // incompatible track choice.
    syncTrackFilter(filtered);
    if (selectedTrack) {
      var byTrack = [];
      for (var ti = 0; ti < filtered.length; ti++) {
        if (filtered[ti].track === selectedTrack) byTrack.push(filtered[ti]);
      }
      filtered = byTrack;
    }
    filtered = sortRecords(filtered);

    // Update meta
    if (countEl) countEl.textContent = String(filtered.length);
    setTabCount("main", filtered.length);
    if (updatedEl) {
      if (payload.updatedAt) {
        updatedEl.textContent = formatDateTime(payload.updatedAt);
        updatedEl.setAttribute("datetime", payload.updatedAt);
      } else {
        updatedEl.textContent = t("meta.unknown");
        updatedEl.removeAttribute("datetime");
      }
    }

    if (filtered.length === 0) {
      tbody.innerHTML = "";
      if (emptyEl) emptyEl.hidden = false;
      if (errorEl) errorEl.hidden = true;
    } else {
      if (emptyEl) emptyEl.hidden = true;
      if (errorEl) errorEl.hidden = true;
      var fastest = IS_ALL ? buildFastestByClass(records) : null;
      var rows = [];
      for (var i = 0; i < filtered.length; i++) {
        rows.push(renderRecordRow(filtered[i], i + 1, fastest));
      }
      tbody.innerHTML = rows.join("");
    }

    if (IS_ALL) return;

    // On the leaderboard page, three tabs share one panel:
    // main leaderboard, cardboard kart and 拟人 runs.
    var specialRows = sortRecords(getSpecialRecords());
    setTabCount("special", specialRows.length);
    if (specialTbody) {
      if (specialRows.length === 0) {
        specialTbody.innerHTML = "";
      } else {
        var sRows = [];
        for (var si = 0; si < specialRows.length; si++) {
          sRows.push(renderRecordRow(specialRows[si], si + 1));
        }
        specialTbody.innerHTML = sRows.join("");
      }
    }
    if (specialEmptyEl) specialEmptyEl.hidden = specialRows.length !== 0;

    var personifiedRows = sortRecords(getPersonifiedRecords());
    setTabCount("personified", personifiedRows.length);
    if (personifiedTbody) {
      if (personifiedRows.length === 0) {
        personifiedTbody.innerHTML = "";
      } else {
        var pRows = [];
        for (var pi = 0; pi < personifiedRows.length; pi++) {
          pRows.push(renderRecordRow(personifiedRows[pi], pi + 1));
        }
        personifiedTbody.innerHTML = pRows.join("");
      }
    }
    if (personifiedEmptyEl) personifiedEmptyEl.hidden = personifiedRows.length !== 0;

    var tabCounts = { main: filtered.length, special: specialRows.length, personified: personifiedRows.length };
    var wantTab = activeTab;
    if (!tabCounts[wantTab]) {
      for (var ti = 0; ti < TAB_ORDER.length; ti++) {
        if (tabCounts[TAB_ORDER[ti]]) {
          wantTab = TAB_ORDER[ti];
          break;
        }
      }
    }
    switchTab(wantTab);
  }

  function renderRecordRow(record, index, fastest) {
    var tags = Array.isArray(record.tags) && record.tags.length
      ? record.tags
      : [record.group || record.theme];
    var trackRaw = record.track || "";
    var trackInfo = localizedTrack(trackRaw);
    var track = escapeHtml(trackInfo.text || "—") +
      (trackInfo.isOriginal
        ? ' <span class="track-original">' + escapeHtml(t("track.originalName")) + "</span>"
        : "");
    var best = escapeHtml(record.record || record.bestRecord || "—");
    var kart = escapeHtml(record.kart || record.car || "");
    var setup = escapeHtml(record.setup || record.modification || "");
    var publishedAt = escapeHtml(formatPublishedAt(record.publishedAt || ""));
    var authorName = escapeHtml(record.author || "—");
    var authorUrl = normalizeBiliUrl(record.authorUrl || record.author_url || "");
    var videoUrl = normalizeBiliUrl(record.videoUrl || record.video_url || "");
    var videoTitle = escapeHtml(record.videoTitle || record.video_title || t("video.open"));

    var authorCell = authorUrl
      ? '<a class="author-link" href="' + escapeHtml(authorUrl) + '" target="_blank" rel="noopener noreferrer">' + authorName + "</a>"
      : '<span class="author-plain">' + authorName + "</span>";

    var videoCell;
    if (videoUrl) {
      videoCell =
        '<a class="video-link" href="' + escapeHtml(videoUrl) + '" target="_blank" rel="noopener noreferrer" title="' + videoTitle + '">' +
        '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">' +
        '<path d="M8 7.5v9l8-4.5-8-4.5Z" fill="currentColor"/>' +
        '<rect x="3" y="4" width="18" height="16" rx="4" stroke="currentColor" stroke-width="1.5"/>' +
        "</svg>" +
        "<span>" + escapeHtml(t("video.open")) + "</span>" +
        "</a>";
    } else {
      videoCell = '<span class="video-missing">' + escapeHtml(t("video.missing")) + "</span>";
    }

    var unofficial = isUnofficial(record);
    var kartCell = kart
      ? '<span class="kart-name">' + kart + "</span>" +
        (unofficial && IS_ALL
          ? ' <span class="kart-flag" title="' + escapeHtml(t("status.unofficialHint")) + '">' +
            escapeHtml(t("status.unofficial")) + "</span>"
          : "")
      : '<span class="na">—</span>';
    var setupCell = setup ? '<span class="setup-text">' + setup + "</span>" : '<span class="na">—</span>';
    var groupCell = tags.length
      ? tags.map(function (g) { return '<span class="group-tag">' + escapeHtml(localizedGroup(g)) + "</span>"; }).join(" ")
      : '<span class="na">—</span>';

    var statusCell = "";
    if (IS_ALL) {
      var isBest = !!record.isBest;
      var statusHtml = unofficial
        ? '<span class="status-badge status-unofficial" title="' +
          escapeHtml(t("status.unofficialHint")) + '">' +
          escapeHtml(t("status.unofficial")) + "</span>"
        : isBest
          ? '<span class="status-badge status-best">' + escapeHtml(t("status.best")) + "</span>"
          : '<span class="status-badge status-past">' + escapeHtml(t("status.superseded")) + "</span>";
      var ownClass = recordClass(record);
      if (ownClass !== "normal") {
        var ownLabel = ownClass === "cardboard" ? t("tabs.special") : t("tabs.personified");
        statusHtml = '<span class="status-note status-class">' + escapeHtml(ownLabel) + "</span> " + statusHtml;
      }
      if (!unofficial && isBest && fastest) {
        var trackFastest = fastest[record.track] || {};
        var ms = toMs(record.record);
        var notes = [];
        var otherClasses = [
          { key: "cardboard", label: t("tabs.special") },
          { key: "personified", label: t("tabs.personified") }
        ];
        for (var ci = 0; ci < otherClasses.length; ci++) {
          var other = otherClasses[ci];
          if (other.key === ownClass) continue;
          var otherMs = trackFastest[other.key];
          if (otherMs != null && otherMs < ms) {
            notes.push(
              '<span class="status-note" title="' + escapeHtml(t("status.fasterHint")) + '">' +
              escapeHtml(other.label) + "</span>"
            );
          }
        }
        if (notes.length) statusHtml += " " + notes.join(" ");
      }
      statusCell = '<td class="col-status">' + statusHtml + "</td>";
    }

    return (
      "<tr>" +
      '<td class="col-index">' + index + "</td>" +
      '<td class="col-group">' + groupCell + "</td>" +
      '<td class="col-track">' + track + "</td>" +
      '<td class="col-record"><span class="record-time">' + best + "</span></td>" +
      statusCell +
      '<td class="col-kart">' + kartCell + "</td>" +
      '<td class="col-setup">' + setupCell + "</td>" +
      '<td class="col-date">' + publishedAt + "</td>" +
      '<td class="col-author">' + authorCell + "</td>" +
      '<td class="col-link">' + videoCell + "</td>" +
      "</tr>"
    );
  }

  function renderUpRow(up, index) {
    var name = escapeHtml(up.name || "—");
    var uid = escapeHtml(up.uid || "—");
    var authorUrl = normalizeBiliUrl(up.authorUrl || "");
    var nameCell = authorUrl
      ? '<a class="author-link" href="' + escapeHtml(authorUrl) + '" target="_blank" rel="noopener noreferrer">' + name + "</a>"
      : '<span class="author-plain">' + name + "</span>";
    var spaceCell = authorUrl
      ? '<a class="video-link" href="' + escapeHtml(authorUrl) + '" target="_blank" rel="noopener noreferrer"><span>' +
        escapeHtml(t("ups.col.space")) + "</span></a>"
      : '<span class="video-missing">' + escapeHtml(t("video.missing")) + "</span>";
    var num = function (v) {
      return '<span class="record-time">' + escapeHtml(String(v == null ? 0 : v)) + "</span>";
    };
    return (
      "<tr>" +
      '<td class="col-index">' + index + "</td>" +
      '<td class="col-track">' + nameCell + "</td>" +
      '<td class="col-group">' + uid + "</td>" +
      '<td class="col-record">' + num(up.recordCount) + "</td>" +
      '<td class="col-record">' + num(up.bestCount) + "</td>" +
      '<td class="col-record">' + num(up.collectedCount) + "</td>" +
      '<td class="col-date">' + escapeHtml(formatDate(up.fetchedAt)) + "</td>" +
      '<td class="col-link">' + spaceCell + "</td>" +
      "</tr>"
    );
  }

  function renderUps() {
    var tbody = document.getElementById("record-tbody");
    var emptyEl = document.getElementById("table-empty");
    var errorEl = document.getElementById("table-error");
    var countEl = document.getElementById("record-count");
    var updatedEl = document.getElementById("last-updated");
    if (!tbody) return;

    if (recordsState.loading) {
      tbody.innerHTML = renderLoadingRow(COLSPAN);
      if (emptyEl) emptyEl.hidden = true;
      if (errorEl) errorEl.hidden = true;
      return;
    }
    if (recordsState.error) {
      tbody.innerHTML = "";
      if (emptyEl) emptyEl.hidden = true;
      if (errorEl) errorEl.hidden = false;
      if (countEl) countEl.textContent = "0";
      if (updatedEl) {
        updatedEl.textContent = t("meta.unknown");
        updatedEl.removeAttribute("datetime");
      }
      return;
    }

    var payload = recordsState.data || {};
    var ups = Array.isArray(payload.ups) ? payload.ups : [];
    if (countEl) countEl.textContent = String(ups.length);
    if (updatedEl) {
      if (payload.updatedAt) {
        updatedEl.textContent = formatDateTime(payload.updatedAt);
        updatedEl.setAttribute("datetime", payload.updatedAt);
      } else {
        updatedEl.textContent = t("meta.unknown");
        updatedEl.removeAttribute("datetime");
      }
    }
    if (ups.length === 0) {
      tbody.innerHTML = "";
      if (emptyEl) emptyEl.hidden = false;
      if (errorEl) errorEl.hidden = true;
      return;
    }
    if (emptyEl) emptyEl.hidden = true;
    if (errorEl) errorEl.hidden = true;
    var rows = [];
    for (var i = 0; i < ups.length; i++) {
      rows.push(renderUpRow(ups[i], i + 1));
    }
    tbody.innerHTML = rows.join("");
  }

  function renderCurrentPage() {
    if (IS_UPS) renderUps();
    else renderRecords();
  }

  function loadRecords() {
    recordsState.loading = true;
    recordsState.error = null;
    renderCurrentPage();

    var tasks = [fetchJson(DATA_URL)];
    if (!IS_UPS) {
      tasks.push(fetchJson(SPECIAL_DATA_URL).catch(function (err) {
        console.warn("[records] cardboard table not loaded:", err);
        return { records: [] };
      }));
      tasks.push(fetchJson(PERSONIFIED_DATA_URL).catch(function (err) {
        console.warn("[records] personified table not loaded:", err);
        return { records: [] };
      }));
    }
    return Promise.all(tasks)
      .then(function (results) {
        recordsState.data = results[0];
        recordsState.special = results[1] || null;
        recordsState.personified = results[2] || null;
        recordsState.loading = false;
        renderCurrentPage();
      })
      .catch(function (err) {
        console.error("[records] load failed:", err);
        recordsState.error = err;
        recordsState.loading = false;
        renderCurrentPage();
      });
  }

  // ---------- Wire locale changes to re-render dynamic content ----------
  var _setLocale = setLocale;
  setLocale = function (code, options) {
    _setLocale(code, options);
    // Re-render dynamic content so dates/labels update with locale.
    renderCurrentPage();
  };
  window.I18N.setLocale = setLocale;

  // ---------- Sort ----------
  function initSort() {
    var saved = null;
    try {
      saved = localStorage.getItem(SORT_KEY);
    } catch (_) {
      saved = null;
    }
    sortOrder = ["published-desc", "published-asc", "theme"].indexOf(saved) !== -1
      ? saved
      : DEFAULT_SORT;

    var select = document.getElementById("sort-order");
    if (!select) return;
    select.value = sortOrder;
    select.addEventListener("change", function (e) {
      sortOrder = e.target.value || DEFAULT_SORT;
      try {
        localStorage.setItem(SORT_KEY, sortOrder);
      } catch (_) {
        // ignore storage failures
      }
      renderRecords();
    });
  }

  // ---------- Table tabs ----------
  function setTabCount(name, count) {
    var tabCount = document.getElementById(name + "-count");
    if (tabCount) tabCount.textContent = String(count);
    var panelCount = document.querySelector('[data-aux-count="' + name + '"]');
    if (panelCount) panelCount.textContent = String(count);
  }

  function switchTab(name) {
    activeTab = TAB_ORDER.indexOf(name) !== -1 ? name : DEFAULT_TAB;
    var tabs = document.querySelectorAll("[data-aux-tab]");
    for (var i = 0; i < tabs.length; i++) {
      var active = tabs[i].getAttribute("data-aux-tab") === activeTab;
      tabs[i].setAttribute("aria-selected", active ? "true" : "false");
      tabs[i].tabIndex = active ? 0 : -1;
    }
    for (var ti = 0; ti < TAB_ORDER.length; ti++) {
      var panel = document.getElementById("tabpanel-" + TAB_ORDER[ti]);
      if (panel) panel.hidden = TAB_ORDER[ti] !== activeTab;
    }
  }

  function initTabs() {
    var saved = null;
    try {
      saved = localStorage.getItem(TAB_KEY);
    } catch (_) {
      saved = null;
    }
    switchTab(saved);

    var tabs = document.querySelectorAll("[data-aux-tab]");
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].addEventListener("click", function (e) {
        selectTab(e.currentTarget.getAttribute("data-aux-tab"));
      });
    }

    var tabBar = document.querySelector(".tab-bar");
    if (tabBar) {
      tabBar.addEventListener("keydown", function (e) {
        var idx = TAB_ORDER.indexOf(activeTab);
        var next = null;
        if (e.key === "ArrowLeft") next = TAB_ORDER[(idx - 1 + TAB_ORDER.length) % TAB_ORDER.length];
        else if (e.key === "ArrowRight") next = TAB_ORDER[(idx + 1) % TAB_ORDER.length];
        else if (e.key === "Home") next = TAB_ORDER[0];
        else if (e.key === "End") next = TAB_ORDER[TAB_ORDER.length - 1];
        if (!next) return;
        e.preventDefault();
        selectTab(next);
        var activeBtn = document.querySelector('[data-aux-tab="' + activeTab + '"]');
        if (activeBtn) activeBtn.focus();
      });
    }
  }

  function selectTab(name) {
    switchTab(name);
    try {
      localStorage.setItem(TAB_KEY, activeTab);
    } catch (_) {
      // ignore storage failures
    }
  }

  // ---------- Theme ----------
  var themeMedia = window.matchMedia
    ? window.matchMedia("(prefers-color-scheme: dark)")
    : null;

  function resolveThemeMode(mode) {
    return mode === "light" || mode === "dark" ? mode : DEFAULT_THEME;
  }

  function syncTheme(mode) {
    var resolved = themeMedia && themeMedia.matches ? "dark" : "light";
    if (mode === "light" || mode === "dark") resolved = mode;
    document.documentElement.setAttribute("data-theme", resolved);
    var buttons = document.querySelectorAll("[data-theme-mode]");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].setAttribute("aria-pressed", buttons[i].getAttribute("data-theme-mode") === mode ? "true" : "false");
    }
  }

  function initTheme() {
    var saved = null;
    try {
      saved = localStorage.getItem(THEME_KEY);
    } catch (_) {
      saved = null;
    }
    var mode = resolveThemeMode(saved);
    syncTheme(mode);

    var buttons = document.querySelectorAll("[data-theme-mode]");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].addEventListener("click", function (e) {
        var next = resolveThemeMode(e.currentTarget.getAttribute("data-theme-mode"));
        try {
          localStorage.setItem(THEME_KEY, next);
        } catch (_) {
          // ignore storage failures
        }
        syncTheme(next);
      });
    }

    if (themeMedia) {
      var onChange = function () {
        var current = null;
        try {
          current = localStorage.getItem(THEME_KEY);
        } catch (_) {
          current = null;
        }
        if (resolveThemeMode(current) === DEFAULT_THEME) syncTheme(DEFAULT_THEME);
      };
      if (themeMedia.addEventListener) themeMedia.addEventListener("change", onChange);
      else if (themeMedia.addListener) themeMedia.addListener(onChange);
    }
  }

  // ---------- Boot ----------
  function boot() {
    initI18n();
    initTheme();
    initSort();
    initTabs();

    var groupFilter = document.getElementById("group-filter");
    if (groupFilter) {
      groupFilter.addEventListener("change", function (e) {
        selectedGroup = e.target.value || "";
        renderRecords();
      });
    }

    var trackFilter = document.getElementById("track-filter");
    if (trackFilter) {
      trackFilter.addEventListener("change", function (e) {
        selectedTrack = e.target.value || "";
        renderRecords();
      });
    }

    loadRecords();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
