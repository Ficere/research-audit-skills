// Service worker: receives captures from the popup/content script and stores them
// in chrome.storage.local with a deterministic dedupe key. No network calls.
"use strict";

function normKey(s) {
  return String(s || "").toLowerCase().replace(/[^a-z0-9\u4e00-\u9fff]+/g, " ").trim();
}

function dedupeKey(cap) {
  const doi = (cap.page && cap.page.doi ? cap.page.doi : "").toLowerCase();
  if (doi) return "doi:" + doi;
  return "title:" + normKey(cap.page && cap.page.title) + ":" + (cap.page && cap.page.year ? cap.page.year : "");
}

chrome.runtime.onMessage.addListener(function (msg, sender, sendResponse) {
  if (!msg || msg.type !== "save_capture") return;
  const key = dedupeKey(msg.capture || {});
  chrome.storage.local.get({ library: {} }, function (data) {
    const lib = data.library || {};
    const prev = lib[key];
    const rec = {
      key: key,
      page: (msg.capture || {}).page || {},
      blocks: (msg.capture || {}).blocks || [],
      references: (msg.capture || {}).references || [],
      capture: (msg.capture || {}).capture || {},
      saved_at: new Date().toISOString(),
      duplicate_of_existing: !!prev,
    };
    if (prev) {
      // keep both versions but record the merge instead of overwriting silently
      rec.conflict_with = prev.saved_at || "";
      rec.previous_saved_at = prev.saved_at || "";
      if (prev.page && prev.page.title !== rec.page.title) {
        rec.title_conflict = { existing: prev.page.title, incoming: rec.page.title };
      }
    }
    lib[key] = rec;
    chrome.storage.local.set({ library: lib }, function () {
      sendResponse({ ok: true, key: key, deduped: !!prev, saved: true });
    });
  });
  return true;
});
