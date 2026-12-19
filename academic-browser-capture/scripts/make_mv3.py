#!/usr/bin/env python3
"""Materialize the optional Manifest V3 extension template (templates/mv3/extension.template.json)
into <work>/extension.

Only needed when the case/workflow explicitly requires a browser extension
(MV3) rather than a one-shot capture. The extension requests activeTab +
scripting + storage only; host access stays optional and user-granted.

Validates manifest JSON and JS syntax (node --check when node is available) and
writes <work>/extension.json with a file manifest + sha256. No network calls.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, sha256_file


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="extension")
    a = ap.parse_args()
    tpl = Path(a.skill) / "templates" / "mv3" / "extension.template.json"
    work = Path(a.work)
    dst = work / a.out
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    spec = json.loads(tpl.read_text(encoding="utf-8"))
    files = []
    for name, content in sorted(spec.get("files", {}).items()):
        target = dst / name
        target.write_text(content, encoding="utf-8")
        files.append({"name": name, "bytes": target.stat().st_size,
                      "sha256": sha256_file(target)[:16]})
    problems = []
    manifest = json.loads((dst / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("manifest_version") != 3:
        problems.append("manifest_version must be 3")
    perms = manifest.get("permissions") or []
    for p in ("activeTab", "scripting"):
        if p not in perms:
            problems.append(f"missing minimal permission {p}")
    for p in ("<all_urls>", "*://*/*"):
        if p in perms:
            problems.append(f"over-broad permission present: {p}")
    if any(h in json.dumps(manifest, ensure_ascii=False) for h in ("<all_urls>", "*://*/*")):
        problems.append("manifest contains wildcard host access")
    node = shutil.which("node")
    js_checks = []
    if node:
        for js in sorted(dst.glob("*.js")):
            r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True, timeout=20)
            js_checks.append({"file": js.name, "ok": r.returncode == 0,
                              "error": (r.stderr or "")[:200] if r.returncode else ""})
            if r.returncode != 0:
                problems.append(f"JS syntax check failed: {js.name}")
    else:
        js_checks.append({"file": "*", "ok": None, "error": "node unavailable; syntax not checked"})
    # validate manifest is valid JSON and closed
    info = {
        "generated": True, "out_dir": str(dst), "manifest": manifest,
        "permissions": perms, "files": files, "js_checks": js_checks,
        "validation": {"status": "PASS" if not problems else "FAIL", "problems": problems},
        "loading": "Open chrome://extensions → Developer mode → Load unpacked → select this directory; "
                   "or launch Chromium with --load-extension=<dir> in the runtime browser tool.",
        "runtime_note": "Each capture is user-triggered; the popup reports failure instead of reusing a "
                        "stale capture. The service worker keeps both versions on key collision and records "
                        "a conflict marker instead of overwriting.",
    }
    jdump(work / "extension.json", info)
    print("MV3", info["validation"]["status"], "files", len(files),
          "js_checks", [(c["file"], c["ok"]) for c in js_checks])
    for p in problems:
        print("  PROBLEM", p)
    print("WROTE", dst, work / "extension.json")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
