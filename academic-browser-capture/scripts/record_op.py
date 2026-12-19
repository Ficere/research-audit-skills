#!/usr/bin/env python3
"""Append an Agent-recorded operation step (e.g. browser-automation tool actions)
to <work>/operation_log.json. Use this when you perform a step the deterministic
scripts did not perform, so the audit trail stays complete and honest.

Example:
  python3 record_op.py --work /app/work --action browser_open \
    --status done --detail "opened snapshot via http://127.0.0.1:PORT/article.html in headless Chromium" \
    --ref '{"url":"http://127.0.0.1:PORT/article.html","screenshot":"/app/work/shot_article.png"}'
"""
from __future__ import annotations

import argparse
import json
import sys

sys.dont_write_bytecode = True
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--action", required=True)
    ap.add_argument("--status", default="done")
    ap.add_argument("--detail", required=True)
    ap.add_argument("--ref", default="{}", help="JSON object with evidence/refs")
    a = ap.parse_args()
    work = Path(a.work)
    path = work / "operation_log.json"
    data = jload(path, []) or []
    if isinstance(data, dict):
        data = data.get("steps", [])
    try:
        ref = json.loads(a.ref)
    except Exception:
        ref = {"raw_ref": a.ref}
    data.append({"action": a.action, "status": a.status, "detail": a.detail,
                 "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "source": "agent_recorded", "refs": ref})
    jdump(path, data)
    print("RECORDED", a.action, "->", path, f"({len(data)} manual steps)")


if __name__ == "__main__":
    main()
