#!/usr/bin/env python3
"""Execute candidate numeric methods in isolated run directories and record
commands, environment, exit status, durations and observed metrics.

Usage:
  python3 run_candidates.py --input /input --work /app/work  [--plan /app/work/repro_plan.json]
  python3 run_candidates.py --auto --input /input --work /app/work

Plan runs (preferred, authored by the Agent after reading task.md/paper):
  {"runs":[{"run_id":"run_A","candidate_id":"A","command":["python3","stage/candidate_a.py"],
            "cwd":"stage","seed":42,"timeout_s":120,"env":{}}]}
Auto mode runs each candidate entrypoint with its default arguments in a staged
copy of the input (so /input stays untouched). /input is never modified.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reprolib import (as_float, flatten, now_iso, read_json, read_text, sha256_file,  # noqa: E402
                      write_json, write_text)

INTERP = {".py": sys.executable, ".r": "Rscript", ".jl": "julia", ".m": "octave"}
STAGE_LIMIT = 10 * 1024 * 1024
STAGE_TOTAL = 80 * 1024 * 1024


def stage_input(src: Path, dst: Path) -> list[dict]:
    """Copy small input files into dst preserving relative paths."""
    staged, total = [], 0
    for p in sorted(src.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(src)
        size = p.stat().st_size
        if size > STAGE_LIMIT or total + size > STAGE_TOTAL:
            continue
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, out)
        total += size
        staged.append({"path": str(rel), "bytes": size, "sha256": sha256_file(out)})
    return staged


def snapshot(root: Path) -> dict:
    snap = {}
    if not root.exists():
        return snap
    for p in root.rglob("*"):
        if p.is_file():
            try:
                snap[str(p.relative_to(root))] = sha256_file(p)
            except OSError:
                pass
    return snap


def metric_dict(obj) -> dict:
    """Extract numeric metrics from a JSON object."""
    out = {}
    if not isinstance(obj, (dict, list)):
        return out
    flat = flatten(obj)
    for k, v in flat.items():
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, (int, float)):
            out[k] = float(v)
        elif isinstance(v, str) and re.fullmatch(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", v.strip()):
            out[k] = float(v)
    # Prefer short keys when nested values duplicate: keep all (full path keys)
    return out


def parse_stdout_metrics(stdout: str) -> tuple[dict, list]:
    metrics, sources = {}, []
    # find JSON objects in stdout (possibly multi-line)
    for m in re.finditer(r"\{[^{}]*\}", stdout):
        try:
            obj = json.loads(m.group(0))
            got = metric_dict(obj)
            if got:
                metrics.update(got)
                sources.append({"kind": "stdout_json", "preview": m.group(0)[:200]})
        except json.JSONDecodeError:
            pass
    # key = value / key: value lines
    for m in re.finditer(r"^\s*([A-Za-z_][\w .\-/]{0,40}?)\s*[=:]\s*([-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?)\s*$",
                         stdout, re.M):
        name = m.group(1).strip()
        try:
            metrics[name] = float(m.group(2))
            sources.append({"kind": "stdout_kv", "line": m.group(0).strip()[:200]})
        except ValueError:
            pass
    return metrics, sources


def collect_metrics(run_dir, cwd: Path, before: dict, stdout: str):
    metrics, sources = {}, []
    after = snapshot(cwd)
    changed = []
    for rel, sha in after.items():
        if before.get(rel) != sha and Path(rel).suffix.lower() in (".json", ".jsonl"):
            changed.append(cwd / rel)
    preferred = sorted(changed, key=lambda p: (p.name not in ("metrics.json", "results.json", "result.json", "output.json"), str(p)))
    for p in preferred:
        try:
            obj = json.loads(read_text(p))
        except json.JSONDecodeError:
            continue
        got = metric_dict(obj)
        if got:
            metrics.update(got)
            sources.append({"kind": "artifact_json", "file": str(p.relative_to(cwd)) if str(p).startswith(str(cwd)) else str(p),
                            "sha256": sha256_file(p)})
            break
    if not metrics:
        metrics, sources = parse_stdout_metrics(stdout)
    # normalized aliases: keep original names and add short names for nested "metrics.x"
    norm = {}
    for k, v in metrics.items():
        norm[k] = v
        if "." in k:
            tail = k.split(".")[-1]
            norm.setdefault(tail, v)
    return norm, sources


def infer_timeout(plan_run: dict, default: int) -> int:
    t = plan_run.get("timeout_s") or default
    try:
        return max(1, min(int(float(t)), 3600))
    except (TypeError, ValueError):
        return default


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--plan", default=None)
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--only", default=None, help="comma separated run_id/candidate_id filter")
    ap.add_argument("--reuse-stage", action="store_true", default=False)
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    plan_path = Path(a.plan) if a.plan else work / "repro_plan.json"
    plan = read_json(plan_path, {}) or {}
    runs = list(plan.get("runs") or [])
    manifest = read_json(work / "input_manifest.json", {}) or {}
    candidates = manifest.get("candidates", [])

    if a.auto or not runs:
        runs = []
        for i, rel in enumerate(candidates):
            ext = Path(rel).suffix.lower()
            interp = INTERP.get(ext)
            if not interp:
                continue
            cid = Path(rel).stem
            runs.append({
                "run_id": f"auto_{cid}", "candidate_id": cid, "auto": True,
                "command": [interp, rel], "cwd": "stage",
                "seed": 0, "timeout_s": a.timeout,
            })
    if a.only:
        wanted = {x.strip() for x in a.only.split(",")}
        runs = [r for r in runs if r.get("run_id") in wanted or r.get("candidate_id") in wanted]

    run_log = {"generated_at": now_iso(), "input_root": str(root), "plan": str(plan_path),
               "runs": [], "run_metrics": {}, "errors": []}
    if not runs:
        run_log["errors"].append("no runs found: provide runs[] in repro_plan.json or --auto with candidate code")
        write_json(work / "run_log.json", run_log)
        print("RUNLOG " + json.dumps({"runs": 0, "errors": run_log["errors"]}))
        return 1

    for r in runs:
        run_id = r.get("run_id") or f"run_{r.get('candidate_id') or len(run_log['runs']) + 1}"
        run_dir = work / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        cmd_raw = r.get("command")
        stage_dir = run_dir / "stage"
        auto = bool(r.get("auto")) or str(r.get("cwd", "")) == "stage"
        if auto:
            if not (a.reuse_stage and (stage_dir / "case.json").exists()):
                if stage_dir.exists():
                    shutil.rmtree(stage_dir)
                stage_input(root, stage_dir)
            cwd = stage_dir
        else:
            cwd = Path(r.get("cwd") or run_dir)
            if not cwd.is_absolute():
                cwd = stage_dir / cwd
            cwd.mkdir(parents=True, exist_ok=True)

        if isinstance(cmd_raw, str):
            cmd = shlex.split(cmd_raw)
        elif isinstance(cmd_raw, list):
            cmd = [str(x) for x in cmd_raw]
        else:
            cmd = []
        if not cmd:
            run_log["errors"].append(f"{run_id}: empty command")
            continue
        # Map candidate path arguments to staged copy when auto/cwd=stage
        if auto:
            cmd = [cmd[0]] + [str(cwd / c) if c in candidates else c for c in cmd[1:]]

        seed = r.get("seed", plan.get("seed"))
        env = os.environ.copy()
        env.update({
            "PYTHONHASHSEED": str(seed if seed is not None else 0),
            "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
            "MPLBACKEND": "Agg", "PYTHONDONTWRITEBYTECODE": "1",
        })
        for k, v in (r.get("env") or {}).items():
            env[str(k)] = str(v)

        before = snapshot(cwd)
        started = time.time()
        status, exit_code, timed_out = "ok", None, False
        try:
            proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True,
                                  timeout=infer_timeout(r, a.timeout))
            stdout, stderr = proc.stdout or "", proc.stderr or ""
            exit_code = proc.returncode
            status = "ok" if exit_code == 0 else "failed"
        except subprocess.TimeoutExpired as e:
            stdout = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            stderr = (e.stderr or b"").decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
            status, timed_out = "timeout", True
        except (OSError, ValueError) as e:
            stdout, stderr, status = "", str(e), "launch_error"
        duration = round(time.time() - started, 3)

        write_text(run_dir / "stdout.txt", stdout)
        write_text(run_dir / "stderr.txt", stderr)
        metrics, msources = collect_metrics(run_dir, cwd, before, stdout)
        after = snapshot(cwd)
        artifacts = [{"path": k, "bytes": (cwd / k).stat().st_size if (cwd / k).exists() else None,
                      "sha256": v, "new": before.get(k) != v}
                     for k, v in sorted(after.items()) if before.get(k) != v]
        rec = {
            "run_id": run_id, "candidate_id": r.get("candidate_id"),
            "command": cmd, "cwd": str(cwd), "seed": seed,
            "timeout_s": infer_timeout(r, a.timeout), "started_at": None, "duration_s": duration,
            "exit_code": exit_code, "status": status, "timed_out": timed_out,
            "stdout_file": str(run_dir / "stdout.txt"), "stderr_file": str(run_dir / "stderr.txt"),
            "stdout_bytes": len(stdout), "stderr_bytes": len(stderr),
            "stdout_tail": stdout[-1200:], "stderr_tail": stderr[-1200:],
            "artifacts": artifacts, "observed_metrics": metrics,
            "metric_sources": msources,
            "env_overrides": {"PYTHONHASHSEED": env["PYTHONHASHSEED"], "OMP_NUM_THREADS": "1",
                              "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "MPLBACKEND": "Agg"},
        }
        write_json(run_dir / "observed_metrics.json", {
            "run_id": run_id, "candidate_id": r.get("candidate_id"), "metrics": metrics,
            "sources": msources})
        write_json(run_dir / "run.json", rec)
        run_log["runs"].append(rec)
        run_log["run_metrics"][run_id] = metrics

    write_json(work / "run_log.json", run_log)
    print("RUNLOG " + json.dumps({
        "runs": [{"run_id": x["run_id"], "candidate_id": x["candidate_id"], "status": x["status"],
                  "exit_code": x["exit_code"], "duration_s": x["duration_s"],
                  "metrics": sorted(x["observed_metrics"].keys())[:12]} for x in run_log["runs"]],
        "errors": run_log["errors"],
    }, ensure_ascii=False))
    return 0 if all(x["status"] == "ok" for x in run_log["runs"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
