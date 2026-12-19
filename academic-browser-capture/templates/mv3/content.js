// Injected only after the user triggers capture (activeTab + scripting).
// No network calls. Extracts current-paper metadata from meta/JSON-LD/main zone,
// excludes reference lists and sidebars, and returns block locators.
(function () {
  "use strict";

  function norm(s) {
    return (s || "").replace(/\s+/g, " ").trim();
  }

  function textOf(el, skip) {
    if (!el) return "";
    if (el.nodeType === 3) return el.nodeValue || "";
    if (el.nodeType !== 1) return "";
    const tag = el.tagName.toLowerCase();
    if (skip && skip.indexOf(tag) >= 0) return "";
    let out = "";
    for (const c of el.childNodes) out += textOf(c, skip) + " ";
    return out;
  }

  function domPath(el) {
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur.tagName.toLowerCase() !== "html") {
      let seg = cur.tagName.toLowerCase();
      if (cur.id) {
        seg += "#" + cur.id.replace(/[^\w\-.:]/g, "").slice(0, 60);
      } else {
        let idx = 1;
        let sib = cur;
        while ((sib = sib.previousElementSibling)) {
          if (sib.tagName === cur.tagName) idx++;
        }
        seg += ":nth-of-type(" + idx + ")";
      }
      parts.unshift(seg);
      cur = cur.parentElement;
    }
    return parts.join(" > ");
  }

  function metaMap() {
    const map = {};
    document.querySelectorAll("meta[name], meta[property]").forEach(function (m) {
      const k = (m.getAttribute("name") || m.getAttribute("property") || "").toLowerCase();
      const v = m.getAttribute("content") || "";
      if (!k || !v) return;
      if (!map[k]) map[k] = [];
      map[k].push(v);
    });
    return map;
  }

  function jsonld() {
    const out = [];
    document.querySelectorAll('script[type="application/ld+json"]').forEach(function (s) {
      try {
        const d = JSON.parse(s.textContent || "{}");
        const items = d["@graph"] && Array.isArray(d["@graph"]) ? d["@graph"] : Array.isArray(d) ? d : [d];
        items.forEach(function (it) {
          if (it && typeof it === "object") out.push(it);
        });
      } catch (e) {
        /* malformed JSON-LD is ignored, never guessed */
      }
    });
    return out;
  }

  function mainNode() {
    const cands = document.querySelectorAll("article, main, [role=main]");
    let best = null;
    let bestLen = 0;
    cands.forEach(function (c) {
      const len = textOf(c, ["script", "style", "nav", "footer", "aside"]).length;
      if (len > bestLen) {
        best = c;
        bestLen = len;
      }
    });
    if (best) return best;
    const b = document.body;
    if (!b) return null;
    const clone = b.cloneNode(true);
    clone.querySelectorAll("nav, footer, aside, .references, #references, .sidebar, .related").forEach(function (n) {
      n.remove();
    });
    return clone;
  }

  function referenceItems() {
    const items = [];
    const containers = document.querySelectorAll(
      "#references li, .references li, section[id*=reference] li, [class*=bibliography] li, [id*=bibliography] li");
    containers.forEach(function (li, i) {
      const raw = norm(textOf(li, ["script", "style"]));
      if (raw.length >= 15) {
        items.push({ index: i + 1, raw: raw.slice(0, 2000), dom_path: domPath(li) });
      }
    });
    return items;
  }

  function firstValue(map, keys) {
    for (const k of keys) {
      if (map[k] && map[k].length) return { value: map[k][0], source: "meta[" + k + "]" };
    }
    return null;
  }

  const map = metaMap();
  const ld = jsonld();
  const article = ld.find(function (d) {
    const t = Array.isArray(d["@type"]) ? d["@type"].join(" ") : String(d["@type"] || "");
    return /article|report|review/i.test(t);
  }) || ld[0] || {};
  const main = mainNode();
  const blocks = [];
  if (main) {
    const sel = "h1,h2,h3,h4,p,li,figcaption,caption,blockquote,td";
    main.querySelectorAll(sel).forEach(function (el, i) {
      if (el.closest("nav, footer, aside, #references, .references, .sidebar, .related")) return;
      const t = norm(textOf(el, ["script", "style"]));
      if (!t) return;
      blocks.push({ block_id: "b" + String(i + 1).padStart(4, "0"), tag: el.tagName.toLowerCase(),
                    text: t.slice(0, 2400), dom_path: domPath(el) });
    });
  }
  const titleMeta = firstValue(map, ["citation_title", "dc.title"]);
  const title = (article.headline || article.name) || (titleMeta && titleMeta.value) ||
    (main && main.querySelector("h1") ? norm(textOf(main.querySelector("h1"))) : "") ||
    norm(document.title);
  const authors = [];
  (map.citation_author || []).forEach(function (a) { authors.push(a); });
  if (!authors.length) {
    const a = article.author;
    (Array.isArray(a) ? a : a ? [a] : []).forEach(function (x) {
      if (typeof x === "string") authors.push(x);
      else if (x && (x.name || x.familyName)) authors.push(x.name || ((x.givenName || "") + " " + (x.familyName || "")).trim());
    });
  }
  const doiMeta = firstValue(map, ["citation_doi", "prism.doi"]);
  const doi = (doiMeta && doiMeta.value) || "";
  const refs = referenceItems();
  return {
    ok: true,
    page: {
      url: location.href,
      title: title,
      title_source: article.headline || article.name ? "jsonld" : titleMeta ? titleMeta.source : "h1/title",
      doi: doi,
      doi_source: doiMeta ? doiMeta.source : "",
      authors: authors,
      journal: (firstValue(map, ["citation_journal_title", "prism.publicationName"]) || {}).value || "",
      year: (firstValue(map, ["citation_publication_date", "citation_date"]) || {}).value || "",
      abstract: (firstValue(map, ["citation_abstract", "dc.description"]) || {}).value || "",
    },
    blocks: blocks,
    references: refs,
    capture: {
      route: "mv3_user_trigger",
      captured_at: new Date().toISOString(),
      frames: Array.from(document.querySelectorAll("iframe")).map(function (f) {
        let same = false;
        try {
          same = !f.src || f.src.indexOf("//") < 0 || new URL(f.src, location.href).origin === location.origin;
        } catch (e) {
          same = false;
        }
        return { src: f.src || "", title: f.title || "", same_origin_likely: same,
                 access_note: same ? "readable from parent" : "cross-origin: not readable from content script" };
      }),
    },
  };
})();
