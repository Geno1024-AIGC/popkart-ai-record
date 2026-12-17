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
    document.title = t("brand.title", document.title);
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

  function formatDateTime(isoString) {
    if (!isoString) return t("meta.unknown", "—");
    var d = new Date(isoString);
    if (isNaN(d.getTime())) {
      // Maybe it's a plain date like YYYY-MM-DD; show as-is.
      return String(isoString);
    }
    var lang = currentLocale === "ko" ? "ko-KR" : "zh-CN";
    try {
      return new Intl.DateTimeFormat(lang, {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit"
      }).format(d);
    } catch (_) {
      return d.toLocaleString();
    }
  }

  function formatDate(isoString) {
    if (!isoString) return "—";
    // If it's already a plain YYYY-MM-DD, keep it tidy.
    if (/^\d{4}-\d{2}-\d{2}$/.test(isoString)) return isoString;
    var d = new Date(isoString);
    if (isNaN(d.getTime())) return String(isoString);
    var lang = currentLocale === "ko" ? "ko-KR" : "zh-CN";
    try {
      return new Intl.DateTimeFormat(lang, {
        year: "numeric",
        month: "2-digit",
        day: "2-digit"
      }).format(d);
    } catch (_) {
      return isoString;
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
  var recordsState = {
    loading: true,
    error: null,
    data: null
  };

  function renderRecords() {
    var tbody = document.getElementById("record-tbody");
    var emptyEl = document.getElementById("table-empty");
    var errorEl = document.getElementById("table-error");
    var countEl = document.getElementById("record-count");
    var updatedEl = document.getElementById("last-updated");
    if (!tbody) return;

    if (recordsState.loading) {
      tbody.innerHTML =
        '<tr class="loading-row"><td colspan="9">' +
        '<div class="empty-state"><span class="spinner" aria-hidden="true"></span>' +
        '<span>' + escapeHtml(t("table.loading")) + "</span></div>" +
        "</td></tr>";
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
    var records = Array.isArray(payload.records) ? payload.records : [];

    // Update meta
    if (countEl) countEl.textContent = String(records.length);
    if (updatedEl) {
      if (payload.updatedAt) {
        updatedEl.textContent = formatDateTime(payload.updatedAt);
        updatedEl.setAttribute("datetime", payload.updatedAt);
      } else {
        updatedEl.textContent = t("meta.unknown");
        updatedEl.removeAttribute("datetime");
      }
    }

    if (records.length === 0) {
      tbody.innerHTML = "";
      if (emptyEl) emptyEl.hidden = false;
      if (errorEl) errorEl.hidden = true;
      return;
    }

    if (emptyEl) emptyEl.hidden = true;
    if (errorEl) errorEl.hidden = true;

    var rows = [];
    for (var i = 0; i < records.length; i++) {
      rows.push(renderRecordRow(records[i], i + 1));
    }
    tbody.innerHTML = rows.join("");
  }

  function renderRecordRow(record, index) {
    var group = escapeHtml(record.group || record.theme || "");
    var track = escapeHtml(record.track || "—");
    var best = escapeHtml(record.record || record.bestRecord || "—");
    var kart = escapeHtml(record.kart || record.car || "");
    var setup = escapeHtml(record.setup || record.modification || "");
    var publishedAt = escapeHtml(formatDate(record.publishedAt || ""));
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

    var kartCell = kart ? '<span class="kart-name">' + kart + "</span>" : '<span class="na">—</span>';
    var setupCell = setup ? '<span class="setup-text">' + setup + "</span>" : '<span class="na">—</span>';
    var groupCell = group ? '<span class="group-tag">' + group + "</span>" : '<span class="na">—</span>';

    return (
      "<tr>" +
      '<td class="col-index">' + index + "</td>" +
      '<td class="col-group">' + groupCell + "</td>" +
      '<td class="col-track">' + track + "</td>" +
      '<td class="col-record"><span class="record-time">' + best + "</span></td>" +
      '<td class="col-kart">' + kartCell + "</td>" +
      '<td class="col-setup">' + setupCell + "</td>" +
      '<td class="col-date">' + publishedAt + "</td>" +
      '<td class="col-author">' + authorCell + "</td>" +
      '<td class="col-link">' + videoCell + "</td>" +
      "</tr>"
    );
  }

  function loadRecords() {
    recordsState.loading = true;
    recordsState.error = null;
    renderRecords();

    return fetchJson("data/records.json")
      .then(function (data) {
        recordsState.data = data;
        recordsState.loading = false;
        renderRecords();
      })
      .catch(function (err) {
        console.error("[records] load failed:", err);
        recordsState.error = err;
        recordsState.loading = false;
        renderRecords();
      });
  }

  // ---------- History ----------
  var historyState = {
    loading: true,
    error: null,
    data: null
  };

  function normalizeHistory(payload) {
    if (!payload) return [];
    if (Array.isArray(payload)) return payload;
    if (Array.isArray(payload.history)) return payload.history;
    if (Array.isArray(payload.items)) return payload.items;
    return [];
  }

  function renderHistory() {
    var list = document.getElementById("history-list");
    var emptyEl = document.getElementById("history-empty");
    var errorEl = document.getElementById("history-error");
    if (!list) return;

    if (historyState.loading) {
      list.innerHTML =
        '<li class="history-loading">' +
        '<span class="spinner" aria-hidden="true"></span>' +
        "<span>" + escapeHtml(t("history.loading")) + "</span>" +
        "</li>";
      list.hidden = false;
      if (emptyEl) emptyEl.hidden = true;
      if (errorEl) errorEl.hidden = true;
      return;
    }

    if (historyState.error) {
      list.innerHTML = "";
      list.hidden = true;
      if (emptyEl) emptyEl.hidden = true;
      if (errorEl) errorEl.hidden = false;
      return;
    }

    var items = normalizeHistory(historyState.data);
    if (items.length === 0) {
      list.innerHTML = "";
      list.hidden = true;
      if (emptyEl) emptyEl.hidden = false;
      if (errorEl) errorEl.hidden = true;
      return;
    }

    list.hidden = false;
    if (emptyEl) emptyEl.hidden = true;
    if (errorEl) errorEl.hidden = true;

    var html = [];
    for (var i = 0; i < items.length; i++) {
      html.push(renderHistoryItem(items[i]));
    }
    list.innerHTML = html.join("");
  }

  function renderHistoryItem(item) {
    var dt = splitDateTime(item.time || item.date || "");
    var summary = escapeHtml(item.summary || item.title || "");
    var detail = escapeHtml(item.detail || item.description || "");
    var badge = item.badge ? '<span class="history-badge">' + escapeHtml(item.badge) + "</span>" : "";

    return (
      '<li class="history-item">' +
        '<div class="history-time">' +
          '<span class="history-date">' + escapeHtml(dt.date) + "</span>" +
          (dt.time ? '<span class="history-clock">' + escapeHtml(dt.time) + "</span>" : "") +
        "</div>" +
        '<div class="history-body">' +
          '<p class="history-summary">' + badge + summary + "</p>" +
          (detail ? '<p class="history-detail">' + detail + "</p>" : "") +
        "</div>" +
      "</li>"
    );
  }

  function loadHistory() {
    historyState.loading = true;
    historyState.error = null;
    renderHistory();

    return fetchJson("data/history.json")
      .then(function (data) {
        historyState.data = data;
        historyState.loading = false;
        renderHistory();
      })
      .catch(function (err) {
        console.error("[history] load failed:", err);
        historyState.error = err;
        historyState.loading = false;
        renderHistory();
      });
  }

  // ---------- Wire locale changes to re-render dynamic content ----------
  var _setLocale = setLocale;
  setLocale = function (code, options) {
    _setLocale(code, options);
    // Re-render dynamic content so dates/labels update with locale.
    renderRecords();
    renderHistory();
  };
  window.I18N.setLocale = setLocale;

  // ---------- Boot ----------
  function boot() {
    initI18n();
    loadRecords();
    loadHistory();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
