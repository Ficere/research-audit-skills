// Popup: user-triggered capture. activeTab + scripting cover the current tab; no
// host permissions are requested at install. Storage is written on explicit Save.
"use strict";

let lastCapture = null;
const out = document.getElementById("out");

function show(obj) {
  out.textContent = typeof obj === "string" ? obj : JSON.stringify(obj, null, 2);
}

document.getElementById("capture").addEventListener("click", async function () {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id) {
      show("No active tab; cannot capture.");
      return;
    }
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id, allFrames: false },
      files: ["content.js"],
    });
    const res = results && results[0] && results[0].result;
    if (!res || !res.ok) {
      show("Extraction failed: no readable result from the active tab. Do not invent fields.");
      return;
    }
    lastCapture = res;
    show({
      title: res.page.title,
      title_source: res.page.title_source,
      doi: res.page.doi,
      authors: res.page.authors,
      journal: res.page.journal,
      year: res.page.year,
      blocks: res.blocks.length,
      references: res.references.length,
      frames: res.capture.frames,
    });
  } catch (e) {
    show("Capture failed (permission / restricted page / change of DOM): " + (e && e.message ? e.message : e));
  }
});

document.getElementById("save").addEventListener("click", function () {
  if (!lastCapture) {
    show("Nothing to save: capture first.");
    return;
  }
  chrome.runtime.sendMessage({ type: "save_capture", capture: lastCapture }, function (resp) {
    show({ save: resp || { ok: false, error: "no response from service worker" } });
  });
});
