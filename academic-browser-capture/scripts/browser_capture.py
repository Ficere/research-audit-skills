#!/usr/bin/env python3
"""Optional live-page capture with Playwright (Python). Falls back with a clear
message when Playwright is not installed; never pretends to have visited a page.

A saved snapshot path can be assigned with --snapshot <file> (no browser needed):
the file is copied to <work>/pages/<label>.html and a snapshot capture record is
written with route="source_snapshot".

Usage:
  python3 browser_capture.py --url https://publisher.example/article/123 --label article
  python3 browser_capture.py --snapshot /input/article.html --label article
Outputs: <work>/pages/<label>.html, <work>/capture_<label>.json
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys

sys.dont_write_bytecode = True
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, sha256_file

SIGNAL_RX = {
    "login_wall": r"(sign in|log in|login|登录|注册).{0,40}(to continue|to view|required|access|下载|查看)",
    "paywall": r"(purchase (pdf|article)|rent this article|buy (article|pdf)|subscribe to (read|view|continue)|access through your institution|查看全文|购买)",
    "captcha": r"(captcha|verify you are human|cloudflare|are you a robot|人机验证)",
    "forbidden": r"(403 forbidden|access denied|not authorised|not authorized|无权限|拒绝访问)",
    "rate_limited": r"(429 too many requests|rate limit exceeded|too many requests)",
    "timeout": r"(504 gateway time-?out|request timed out|timed out)",
    "js_required": r"(enable javascript|javascript is required|需要启用 javascript)",
}


def snapshot(args, work: Path):
    src = Path(args.snapshot)
    if not src.is_file():
        print("SNAPSHOT_MISSING", src)
        return 2
    (work / "pages").mkdir(parents=True, exist_ok=True)
    dst = work / "pages" / f"{args.label}.html"
    shutil.copyfile(src, dst)
    rec = {
        "label": args.label, "route": "source_snapshot", "url": args.url or "",
        "source_path": str(src), "saved_html": str(dst), "sha256": sha256_file(dst),
        "http_status": None, "browser": None,
        "notes": ["Parsed from the unchanged source HTML supplied with the case; no live "
                  "publisher page was visited. Source-snapshot HTTP vs live publisher are "
                  "kept separate in operation_log.json."],
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    jdump(work / f"capture_{args.label}.json", rec)
    print("SNAPSHOT_COPIED", dst)
    print("ROUTE source_snapshot sha256", rec["sha256"][:16])
    return 0


def live(args, work: Path):
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except Exception as e:  # noqa: BLE001
        print("PLAYWRIGHT_PYTHON_UNAVAILABLE", type(e).__name__)
        print("FALLBACK: use the runtime browser-automation tool to open the page, save its "
              "outer HTML under <work>/pages/<label>.html and write a capture record; or pass "
              "--snapshot <saved.html> if the case supplies an unchanged snapshot. Do not claim "
              "live-browser execution without it.")
        return 3
    (work / "pages").mkdir(parents=True, exist_ok=True)
    out_html = work / "pages" / f"{args.label}.html"
    rec = {"label": args.label, "route": "live_browser", "url": args.url, "saved_html": str(out_html),
           "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "frames": [], "notes": []}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=["--disable-dev-shm-usage"])
            rec["browser"] = {"name": "chromium", "version": browser.version}
            ctx = browser.new_context(viewport={"width": 1366, "height": 900},
                                      locale=args.locale, user_agent=args.user_agent or None)
            page = ctx.new_page()
            resp = page.goto(args.url, wait_until="domcontentloaded", timeout=args.timeout_ms)
            rec["http_status"] = resp.status if resp else None
            try:
                page.wait_for_load_state("networkidle", timeout=min(args.timeout_ms, 8000))
            except Exception:
                rec["notes"].append("networkidle wait timed out; DOM captured after domcontentloaded + delay")
            page.wait_for_timeout(args.wait_ms)
            if args.scroll:
                for _ in range(args.scroll):
                    page.mouse.wheel(0, 1600)
                    page.wait_for_timeout(350)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(200)
            for fi, fr in enumerate(page.frames):
                frec = {"index": fi, "url": fr.url, "name": fr.name,
                        "same_origin_as_top": _same_origin(fr.url, page.url)}
                try:
                    content = fr.content()
                    frec["dom_chars"] = len(content)
                    fpath = work / "pages" / f"{args.label}.frame{fi}.html"
                    fpath.write_text(content, encoding="utf-8")
                    frec["saved_html"] = str(fpath)
                    fpath2 = work / "pages" / f"{args.label}.frame{fi}.html"
                    fpath2.write_text(content, encoding="utf-8")
                except Exception as e:  # noqa: BLE001
                    frec["error"] = f"{type(e).__name__}: {e}"
                frec["extension_can_read_parent"] = bool(frec["same_origin_as_top"] or fi == 0)
                if not frec["extension_can_read_parent"]:
                    rec["notes"].append(
                        f"frame {fi} ({fr.url}) is cross-origin: a content script cannot read it "
                        "from the top document; require host permission for its origin or report "
                        "it as inaccessible rather than inventing content")
                rec["frames"].append(frec)
            html = page.content()
            out_html.write_text(html, encoding="utf-8")
            rec["sha256"] = sha256_file(out_html)
            rec["final_url"] = page.url
            rec["page_title"] = page.title()
            rec["html_chars"] = len(html)
            if args.screenshot:
                shot = work / f"shot_{args.label}.png"
                try:
                    page.screenshot(path=str(shot), full_page=args.full_page)
                    rec["screenshot"] = str(shot)
                except Exception as e:  # noqa: BLE001
                    rec["notes"].append(f"screenshot failed: {type(e).__name__}")
            text = ""
            try:
                text = page.inner_text("body")[:120000]
            except Exception:
                pass
            rec["signals"] = detect(text)
            browser.close()
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"
        jdump(work / f"capture_{args.label}.json", rec)
        print("CAPTURE_FAILED", rec["error"])
        return 4
    jdump(work / f"capture_{args.label}.json", rec)
    print("CAPTURED", args.url, "status", rec.get("http_status"), "chars", rec.get("html_chars"),
          "frames", len(rec["frames"]), "signals", sorted(rec.get("signals", {}).keys()))
    print("WROTE", out_html, work / f"capture_{args.label}.json")
    return 0


def _same_origin(a: str, b: str) -> bool:
    try:
        ua, ub = urllib.parse.urlparse(a), urllib.parse.urlparse(b)
        return (ua.scheme, ua.netloc) == (ub.scheme, ub.netloc)
    except Exception:  # noqa: BLE001
        return False


def detect(text: str):
    import re
    out = {}
    for k, rx in SIGNAL_RX.items():
        m = re.search(rx, text, re.I)
        if m:
            out[k] = {"matched": m.group(0)[:120], "offset": m.start()}
    return out or {"ok": {"matched": "no access-blocking signal in body text"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="")
    ap.add_argument("--snapshot", default="")
    ap.add_argument("--label", default="page1")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--wait-ms", type=int, default=1200)
    ap.add_argument("--timeout-ms", type=int, default=30000)
    ap.add_argument("--scroll", type=int, default=2)
    ap.add_argument("--locale", default="en-US")
    ap.add_argument("--user-agent", default="")
    ap.add_argument("--screenshot", action="store_true")
    ap.add_argument("--full-page", action="store_true")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    if a.snapshot:
        sys.exit(snapshot(a, work))
    if not a.url:
        ap.error("--url or --snapshot is required")
    sys.exit(live(a, work))


if __name__ == "__main__":
    main()
