#!/usr/bin/env python3
"""Assemble deliverables from a validated tracking run.

Reads  <work>/run.json + subscription.json + records.json + state.json + inventory.json
Writes <out>/tracking_report.md, new_items.json, events.json, digest.json, evidence.json,
       state.json, replay.json, run_notes.md, result.json (all UTF-8 text).
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from normlib import jdump, jload
from validate_tracking import validate_run

TYPE_ZH = {
    "new_discovery": "新发现", "version_update": "版本更新", "metadata_update": "元数据更新",
    "retraction": "撤稿", "correction": "更正/勘误", "backfill_old": "旧文献延迟入库",
    "duplicate_existing": "已见重复", "out_of_window": "窗口外", "unchanged": "无变化",
    "undated": "无日期", "unlinked_notice": "未关联公告",
}


def esc(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def record_line(ev):
    """Format one evidence-record dict as source:source_id."""
    if not isinstance(ev, dict):
        return ""
    return f"{ev.get('source')}:{ev.get('source_id')}"


def render_report(run, subscription, inventory, notes_warnings):
    c = run["counts"]
    win = run["window"]
    L = [f"# 最新文献发现与追踪报告 — {run.get('case_id')}",
         "",
         "> 由 `latest-literature-tracking` Skill 生成；每个事件都带来源记录与窗口/快照依据，可按窗口与版本复算。"
         "示例输出不代表任何正式案例答案。", "",
         "## 0. 结论摘要", "",
         f"- 订阅：`{esc(subscription.get('subscription_id'))}`；主题：{esc(subscription.get('topic'))}",
         f"- 窗口：`[{esc(win.get('start'))}, {esc(win.get('end'))})`（{esc(win.get('timezone'))}）；"
         f"window_key `{run.get('window_key')}`",
         f"- 连续性：`{run['continuity'].get('status')}`（上一窗口结束 "
         f"{esc(run['continuity'].get('previous_end'))} → 本窗口开始 {esc(run['continuity'].get('start'))}）",
         f"- 输入记录 {c['records_in']} 条 → 作品 {c['works_in']} 个；事件 {c['events']} 条；"
         f"新发现 {c['new_discovery']}、版本更新 {c['version_update']}、撤稿 {c['retraction']}、"
         f"更正 {c['correction']}、旧文献延迟入库 {c['backfill_old']}、已见重复 {c['duplicate_existing']}、"
         f"窗口外 {c['out_of_window']}、无日期 {c['undated']}、无变化 {c['unchanged']}",
         f"- 提醒：digest `{run['digest'].get('digest_id')}`，{c['alert_items']} 条合并提醒、"
         f"{c['deferred']} 条延后、{c['suppressed_total']} 个事件被抑制",
         f"- 来源覆盖：配置 {len(run['source_coverage'].get('configured', []))}、观测 {len(run['source_coverage'].get('observed', []))}、"
         f"缺失 {len(run['source_coverage'].get('missing', []))}、状态异常 {run['source_coverage'].get('bad_status_count')}",
         ""]

    L += ["## 1. 订阅配置与窗口", "",
          f"- 查询：{esc(subscription.get('query'))}" + (f"；queries={esc(subscription.get('queries'))}" if subscription.get("queries") else ""),
          f"- 来源：{', '.join(subscription.get('sources', [])) or '（未指定）'}",
          f"- 提醒策略：`{json.dumps(run['digest'].get('policy'), ensure_ascii=False)}`",
          f"- 水位：`{esc(subscription.get('watermark'))}`；上一窗口：`{esc((subscription.get('provenance') or {}).get('previous_window'))}`",
          ""]

    L += ["## 2. 窗口连续性与来源覆盖", ""]
    cont = run["continuity"]
    L.append(f"- 连续性：`{cont.get('status')}`" + (f" — {esc(cont.get('note'))}" if cont.get("note") else ""))
    cov = run["source_coverage"]
    if cov.get("missing"):
        L.append(f"- 配置了但本窗口无记录的来源：{', '.join(cov['missing'])}")
    if cov.get("status_events"):
        L.append("- 来源状态记录：")
        for st in cov["status_events"]:
            L.append(f"  - `{esc(st.get('source') or st.get('name'))}`: {esc(st.get('status') or st.get('result'))}"
                     + (f"，error={esc(st.get('error'))}" if st.get("error") else ""))
    if not cov.get("missing") and not cov.get("status_events"):
        L.append("- 未报告来源缺失/限流状态。")
    L.append("")

    L += ["## 3. 新发现（相对上一快照新增，且发表于本窗口）", ""]
    if run["new_items"]:
        L += ["| work_key | 标题 | DOI / arXiv | 首次发表 | 来源记录 | 日期来源 |", "|---|---|---|---|---|---|"]
        for e in run["new_items"]:
            evd = e.get("evidence") or []
            ids = " / ".join(x for x in [e.get("doi"), e.get("arxiv")] if x) or "—"
            dsrc = "index/updated" if e.get("date_missing") else "published"
            L.append(f"| `{e['work_key']}` | {esc(e['title'])} | {esc(ids)} | {esc(e.get('published') or '未报告')} | "
                     f"{esc(', '.join(record_line(x) for x in evd[:3]))} | {dsrc} |")
    else:
        L.append("（本窗口无新发现）")
    L.append("")

    ver_updates = [e for e in run["updates"] if e.get("type") == "version_update"]
    meta_updates = [e for e in run["updates"] if e.get("type") == "metadata_update"]
    L += ["## 4. 版本更新 / 更新判定", ""]
    if ver_updates:
        for e in ver_updates:
            L.append(f"- **{esc(e['title'])}**（`{e['work_key']}`，{e.get('subtype') or 'version_update'}）："
                     f"DOI={esc(e.get('doi')) or '—'}，证据 {', '.join(record_line(x) for x in (e.get('evidence') or [])[:3])}；"
                     f"提醒={'是' if e.get('alert') else '否'}（{e.get('alert_reason')}）")
    else:
        L.append("（无版本更新）")
    if meta_updates:
        L.append("- 元数据更新（不进提醒）：")
        for e in meta_updates[:8]:
            evd = e.get("evidence") or []
            L.append(f"  - {esc(e['title'])}（`{e['work_key']}`；"
                     f"{', '.join(record_line(x) for x in evd[:3]) or '—'}）")
    L.append("")

    L += ["## 5. 撤稿 / 更正", ""]
    if run["retractions"] or run["corrections"]:
        for e in run["retractions"] + run["corrections"]:
            L.append(f"- **{TYPE_ZH.get(e['type'], e['type'])}**：{esc(e['title'])}（`{e['work_key']}`，"
                     f"DOI={esc(e.get('doi')) or '—'}）；证据 {', '.join(record_line(x) for x in (e.get('evidence') or [])[:3])}；"
                     f"提醒={'是' if e.get('alert') else '否'}（{e.get('alert_reason')}）")
    else:
        L.append("（无撤稿/更正事件）")
    L.append("")

    L += ["## 6. 被抑制 / 未提醒的事件（重复、旧文献、窗口外、已提醒、冷却、延后）", ""]
    sup = run["digest"].get("suppressed_counts", {})
    if any(sup.values()):
        L.append("- 计数：" + "、".join(f"{k} {v}" for k, v in sup.items() if v))
    by_key = {e["event_key"]: e for e in run["events"]}
    for label, listkey in (("已见重复", "duplicates"), ("旧文献延迟入库（未当新发现提醒）", "backfill"),
                           ("窗口外", "out_of_window"), ("已提醒过", "already_alerted"),
                           ("冷却期抑制", "cooldown"), ("延后到下次", "deferred"),
                           ("无变化", "unchanged"), ("无日期", "undated"), ("未关联公告", "unlinked_notice")):
        keys = run["suppressed"].get(listkey, [])
        if not keys:
            continue
        L.append(f"- **{label}**（{len(keys)}）：")
        for k in keys[:10]:
            e = by_key.get(k, {})
            L.append(f"  - `{e.get('work_key', '')}` {esc(e.get('title', ''))[:90]}（{k}）")
        if len(keys) > 10:
            L.append(f"  - … 其余 {len(keys) - 10} 条见 events.json")
    if not any(sup.values()):
        L.append("（无）")
    L.append("")

    L += ["## 7. 提醒 digest（合并/抑制后的提醒内容）", "",
          f"- digest id：`{run['digest'].get('digest_id')}`；策略上限 {run['digest']['policy'].get('max_items_per_digest')} 条；"
          f"本窗口合并 {len(run['digest'].get('items', []))} 条，延后 {len(run['digest'].get('deferred', []))} 条",
          "- 提醒**只表示追踪事件（新增/更新/撤稿/更正），不是科学结论**。", ""]
    for it in run["digest"].get("items", []):
        L.append(f"### {it['item_id']} · {esc(it['title'])}")
        L.append("")
        L.append(f"- work_key：`{it['work_key']}`；类型：{', '.join(TYPE_ZH.get(t, t) for t in it['types'])}；"
                 f"DOI：{esc(it.get('doi')) or '—'}；arXiv：{esc(it.get('arxiv')) or '—'}；首次发表：{esc(it.get('published')) or '未报告'}")
        L.append(f"- 摘要：{esc(it.get('summary'))}")
        for se in it.get("events", []):
            evd = se.get("evidence") or []
            L.append(f"  - {TYPE_ZH.get(se['type'], se['type'])}"
                     + (f"（{se['subtype']}）" if se.get("subtype") else "")
                     + f"：event_id {se.get('event_id')}；来源 "
                     + ", ".join(f"{x.get('source')}:{x.get('source_id')}" for x in evd[:3]))
        L.append("")
    if run["digest"].get("deferred"):
        L.append("- 延后（剩余配额，下次窗口/下次运行优先提醒）：")
        for d in run["digest"]["deferred"]:
            L.append(f"  - `{d.get('work_key')}` {d.get('type')}（{d.get('event_key')}）")
        L.append("")

    L += ["## 8. 快照状态（下一窗口的去重/水位依据）", "",
          f"- 快照作品数：{len(run['state_next'].get('snapshot', {}))}；"
          f"其中本窗口未见但保留：{sum(1 for e in run['state_next'].get('snapshot', {}).values() if e.get('missing_in_current'))}",
          f"- 已提醒事件键：{len(run['state_next'].get('alerted_event_keys', []))}；"
          f"待处理 pending：{len(run['state_next'].get('pending_alerts', []))}",
          "- 快照保留别名（DOI/arXiv/PMID/title key）与记录指纹，用于下窗口合并预印本/正式版/重复条目。",
          ""]

    L += ["## 9. 不确定性与限制", ""]
    if run.get("warnings"):
        for w in run["warnings"]:
            L.append(f"- {esc(w)}")
    else:
        L.append("- 未记录额外不确定性（不代表不存在；见来源覆盖与窗口连续性）。")
    for w in notes_warnings:
        L.append(f"- ingest: {esc(w)}")
    L.append("- 提醒/事件分类依据输入记录的时间字段（优先 indexed_at，其次 updated/online/published）；"
             "记录未报告日期或来源覆盖不完整时已标记，不补造。")
    L.append("")

    L += ["## 10. 回放与复算（replay）", "",
          f"- 回放步骤：",]
    for i, s in enumerate(run["replay"].get("steps", []), start=1):
        L.append(f"  {i}. {esc(s)}")
    L.append(f"- 本窗口事件键（{len(run['events'])} 个，前 40 个）：")
    for e in run["events"][:40]:
        L.append(f"  - `{e['event_key']}`（{e['type']}，alert={e['alert']}，reason={e.get('alert_reason') or '—'}）")
    if len(run["events"]) > 40:
        L.append(f"  - … 其余 {len(run['events']) - 40} 个见 events.json")
    L.append("- 复算命令：`python3 scripts/track.py --work <work> --state <work>/state.json`（同输入应得到同一 run）；"
             "`python3 scripts/validate_tracking.py --work <work>`（重算比对 + 幂等检查）。")
    L.append("")

    L += ["## 11. 运行记录", "",
          "- 流程：probe_env → discover_input → ingest → Agent 核对/修正规范化文件 → track → "
          "validate_tracking → build_outputs。",
          "- 产物：`tracking_report.md`、`new_items.json`、`events.json`、`digest.json`、`evidence.json`、"
          "`state.json`（state_next，可用于下一窗口/回放）、`replay.json`、`run_notes.md`、`result.json`。",
          f"- 生成文件清单：{', '.join(esc(x) for x in sorted(p.name for p in (Path(__file__).resolve().parent.parent / 'scripts').glob('*.py')))}", ""]
    return "\n".join(L)


def compute_status(run, inventory, subscription):
    enum = inventory.get("contract_status_enum") or ["ok", "partial", "failed"]
    ok_v, partial_v, fail_v = enum[0], enum[1], enum[2]
    insufficient_v = enum[2] if len(enum) > 2 and "insufficient" in enum[2] else partial_v
    c = run["counts"]
    base = ok_v
    if not c["records_in"]:
        base = insufficient_v
    elif run["source_coverage"].get("incomplete"):
        base = partial_v
    if run["continuity"]["status"] in ("gap", "overlap", "unknown"):
        base = partial_v
    if not subscription.get("window", {}).get("start") or not subscription.get("window", {}).get("end"):
        base = partial_v
    if not inventory.get("case_json"):
        base = fail_v
    rank = {ok_v: 0, partial_v: 1, insufficient_v: 1, fail_v: 2}
    asked = run.get("agent_status")
    if asked in rank and rank[asked] > rank.get(base, 0):
        base = asked
    return base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--agent-status", default="")
    a = ap.parse_args()
    work, out, inp = Path(a.work), Path(a.out), Path(a.input)
    out.mkdir(parents=True, exist_ok=True)
    sub = jload(work / "subscription.json")
    rec = jload(work / "records.json") or {}
    st = jload(work / "state.json") or {}
    run = jload(work / "run.json")
    inv = jload(work / "inventory.json") or {}
    ingest_report = jload(work / "ingest_report.json") or {}
    if sub is None or run is None:
        raise SystemExit("missing subscription.json or run.json; run ingest.py and track.py first")
    if a.agent_status:
        run["agent_status"] = a.agent_status
    errors, warnings = validate_run(sub, rec, st, run)
    if errors:
        for e in errors[:20]:
            print("ERROR", e)
        print(f"BUILD REFUSED: {len(errors)} validation errors")
        raise SystemExit(1)

    case = jload(inp / "case.json") or {}
    run["case_id"] = run.get("case_id") or sub.get("case_id") or case.get("case_id")
    status = compute_status(run, inv, sub)
    now = run.get("generated_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    report = render_report(run, sub, inv, ingest_report.get("warnings", []))
    (out / "tracking_report.md").write_text(report + "\n", encoding="utf-8")

    by_key = {e["event_key"]: e for e in run["events"]}
    new_items = run["new_items"]
    digest = run["digest"]
    evidence = {
        "case_id": run["case_id"],
        "generated_at": now,
        "window": run["window"],
        "window_key": run["window_key"],
        "input_records": len(rec.get("records", [])),
        "events": [{"event_id": e["event_id"], "event_key": e["event_key"], "type": e["type"],
                    "work_key": e["work_key"], "title": e["title"], "doi": e.get("doi"),
                    "alert": e["alert"], "alert_reason": e.get("alert_reason"),
                    "evidence": e.get("evidence", [])} for e in run["events"]],
        "source_coverage": run["source_coverage"],
        "continuity": run["continuity"],
        "state_next_snapshot_keys": sorted(run["state_next"].get("snapshot", {}).keys()),
        "warnings": run.get("warnings", []),
    }
    replay = {"case_id": run["case_id"], "window_key": run["window_key"],
              "digest_id": digest.get("digest_id"), "replay": run["replay"],
              "state_next": {"last_window": run["state_next"].get("last_window"),
                             "watermark": run["state_next"].get("watermark"),
                             "alerted_event_keys": run["state_next"].get("alerted_event_keys"),
                             "snapshot": run["state_next"].get("snapshot")}}
    claims = [{
        "claim_id": e["event_id"], "kind": e["type"], "subtype": e.get("subtype", ""),
        "claim": f"{TYPE_ZH.get(e['type'], e['type'])}: {e['title']}",
        "source_id": e["work_key"], "location": f"window {run['window']['start']}..{run['window']['end']}; "
                                                f"records={','.join(record_line(x) for x in (e.get('evidence') or [])[:3])}",
        "evidence": e.get("evidence", []),
        "alert": e["alert"], "alert_reason": e.get("alert_reason", ""),
    } for e in run["events"]]

    result = {
        "case_id": run["case_id"],
        "status": status,
        "skill": "latest-literature-tracking",
        "generated_at": now,
        "result": {
            "subscription": {k: sub.get(k) for k in ("subscription_id", "topic", "query", "sources",
                                                     "timezone", "window", "alert_policy")},
            "window": run["window"],
            "window_key": run["window_key"],
            "continuity": run["continuity"],
            "counts": run["counts"],
            "new_items": new_items,
            "updates": run["updates"],
            "retractions": run["retractions"],
            "corrections": run["corrections"],
            "digest": digest,
            "suppressed_counts": digest.get("suppressed_counts"),
            "source_coverage": run["source_coverage"],
            "report": "tracking_report.md",
        },
        "claims": claims,
        "candidates": new_items,
        "events": run["events"],
        "digest": digest,
        "uncertainties": run.get("warnings", []) + [
            "提醒内容仅表示追踪事件（新增/版本更新/撤稿/更正），不是科学结论。",
        ],
        "source_coverage": run["source_coverage"],
        "artifacts": {"report": "tracking_report.md", "new_items": "new_items.json", "events": "events.json",
                      "digest": "digest.json", "evidence": "evidence.json", "state": "state.json",
                      "replay": "replay.json", "run_notes": "run_notes.md"},
    }
    contract = case.get("output_contract") or {}
    if isinstance(contract, dict):
        extra = sub.get("contract_fields") or {}
        for key in contract:
            if key in result:
                continue
            if key in extra:
                result[key] = extra[key]
            elif key in ("candidates", "items", "new_items", "results", "records", "tracking_results"):
                result[key] = new_items
            elif key in ("events", "changes", "updates"):
                result[key] = run["events"]
            elif key in ("digest", "alerts", "notifications", "reminders", "alert_digest"):
                result[key] = digest
            elif key in ("queries", "subscription", "config"):
                result[key] = sub
            elif key in ("evidence", "sources", "sources_evidence"):
                result[key] = evidence
            elif key in ("report", "report_path"):
                result[key] = "tracking_report.md"
            else:
                result[key] = {"note": "not separately provided; see tracking_report.md / events.json",
                               "contract_key": key}

    jdump(out / "new_items.json", {"case_id": run["case_id"], "window": run["window"], "window_key": run["window_key"],
                                   "new_items": new_items})
    jdump(out / "events.json", {"case_id": run["case_id"], "window": run["window"], "window_key": run["window_key"],
                                "counts": run["counts"], "events": run["events"],
                                "suppressed": run["suppressed"], "warnings": run.get("warnings", [])})
    jdump(out / "digest.json", digest)
    jdump(out / "evidence.json", evidence)
    jdump(out / "state.json", run["state_next"])
    jdump(out / "replay.json", replay)
    jdump(out / "result.json", result)

    notes = [
        f"# run_notes — {run['case_id']}", "",
        f"- generated_at: {now}",
        "- skill: latest-literature-tracking",
        f"- status: {status}",
        f"- window_key: {run['window_key']}",
        f"- continuity: {run['continuity'].get('status')}",
        f"- counts: {json.dumps(run['counts'], ensure_ascii=False)}",
        f"- digest: {digest.get('digest_id')} items={len(digest.get('items', []))} deferred={len(digest.get('deferred', []))}",
        f"- validation: PASS; warnings={len(warnings)}",
        f"- source_coverage.incomplete: {run['source_coverage'].get('incomplete')}",
    ]
    for w in run.get("warnings", []):
        notes.append(f"- warning: {w}")
    for w in ingest_report.get("warnings", []):
        notes.append(f"- ingest_warning: {w}")
    notes += ["", "## files", ""] + [f"- {p.name}" for p in sorted(out.iterdir()) if p.is_file()]
    (out / "run_notes.md").write_text("\n".join(notes) + "\n", encoding="utf-8")

    print(f"CASE_ID {run['case_id']}")
    print(f"STATUS {status}")
    print(f"COUNTS {json.dumps(run['counts'], ensure_ascii=False)}")
    print(f"WARNINGS {len(warnings)}")
    print("WROTE", out)


if __name__ == "__main__":
    main()
