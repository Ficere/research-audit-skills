#!/usr/bin/env python3
"""trace_graph.py — direction-aware citation expansion, related-work discovery and path explanation.

Inputs : work/raw_works.json, work/raw_edges.json, work/identity.json, work/request.json
Outputs: work/graph.json

The request (work/request.json) carries the agent's research intent:
  {"case_id", "question", "seed": {"doi"|"title"|"work_id"|...}, "directions": ["backward","forward"],
   "depth": {"backward": 2, "forward": 1}, "max_nodes": 80, "max_branch": 12,
   "targets": [{"doi": ...} | "doi:..." | {"title": ...}], "query_terms": [...], "max_related": 25}

Direction semantics: every edge is stored as citing -> cited ("A cites B").
  backward expansion follows citing -> cited (references of the seed and their references)
  forward  expansion follows cited -> citing (works that cite the seed and their citers)
Undirected link fields are never traversed (they stay in gaps as unknown-direction links).
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citationlib as L

ID_KINDS = ("doi", "pmid", "pmcid", "arxiv", "openalex", "s2", "corpusid")
NORM = {
    "doi": L.norm_doi, "pmid": L.norm_pmid, "pmcid": L.norm_pmcid, "arxiv": L.norm_arxiv,
    "openalex": L.norm_openalex, "s2": L.norm_s2, "corpusid": L.norm_corpusid,
}


def build_id_index(clusters):
    idx = {k: defaultdict(set) for k in ID_KINDS}
    for cid, c in clusters.items():
        for kind, vals in (c.get("ids") or {}).items():
            if kind in idx:
                for v in vals:
                    idx[kind][v].add(cid)
    return idx


def resolve_spec(spec, clusters, id_index):
    if spec is None:
        return []
    if isinstance(spec, str):
        hit = L.detect_id_from_string(spec)
        if hit:
            spec = {hit[0]: hit[1]}
        else:
            spec = {"title": spec}
    if not isinstance(spec, dict):
        return []
    scores = {}

    def add(cid, s, how):
        if cid not in clusters:
            return
        if cid not in scores or s > scores[cid][0]:
            scores[cid] = (s, how)

    for kind in ID_KINDS:
        v0 = spec.get(kind)
        if isinstance(v0, (str, int)):
            v = NORM[kind](str(v0))
            if v:
                for cid in id_index.get(kind, {}).get(v, set()):
                    add(cid, 3.0, "%s:%s" % (kind, v))
    for key in ("work_id", "cluster_id"):
        if isinstance(spec.get(key), str) and spec[key] in clusters:
            add(spec[key], 3.0, key)
    for key in ("id", "any", "value"):
        v = spec.get(key)
        if isinstance(v, str):
            hit = L.detect_id_from_string(v)
            if hit and hit[0] in id_index:
                for cid in id_index[hit[0]].get(hit[1], set()):
                    add(cid, 3.0, "%s:%s" % (hit[0], hit[1]))
    title = spec.get("title")
    if isinstance(title, str) and title.strip():
        nt = L.norm_title(title)
        for cid, c in clusters.items():
            sim = L.title_similarity(title, c.get("title") or "")
            if sim >= 0.86:
                add(cid, 2.0 if L.norm_title(c.get("title") or "") == nt else round(1.0 + sim, 3),
                    "title similarity %.2f" % sim)
    yf = spec.get("year")
    af = spec.get("first_author") or spec.get("author")
    out = []
    for cid, (s, how) in scores.items():
        c = clusters[cid]
        if yf and c.get("year") and abs(int(yf) - int(c["year"])) > 1:
            continue
        if af and c.get("authors"):
            if L.surname(str(af)) not in {L.surname(a) for a in c["authors"]}:
                continue
        out.append({"work_id": cid, "score": s, "how": how})
    out.sort(key=lambda x: (-x["score"], x["work_id"]))
    return out


def work_text(c):
    return ((c.get("title") or "") + " " + (c.get("abstract") or "")).strip()


def build_edges(raw_edges, r2c):
    edges = {}
    self_loops = 0
    dropped_unknown_nodes = 0
    for e in raw_edges.get("edges", []):
        c1 = r2c.get(e.get("citing"))
        c2 = r2c.get(e.get("cited"))
        if not c1 or not c2:
            dropped_unknown_nodes += 1
            continue
        if c1 == c2:
            self_loops += 1
            continue
        key = (c1, c2)
        if key not in edges:
            edges[key] = {"edge_id": "e_" + L.sha256_text(c1 + ">" + c2)[:10], "citing": c1, "cited": c2,
                          "relation": "cites", "evidence": [], "n_sources": 0, "n_evidence": 0,
                          "strength": 0.0}
        for ev in e.get("evidence", []):
            k = (ev.get("file"), ev.get("pointer"), ev.get("source"))
            if not any((x.get("file"), x.get("pointer"), x.get("source")) == k for x in edges[key]["evidence"]):
                edges[key]["evidence"].append(dict(ev))
    for e in edges.values():
        e["n_evidence"] = len(e["evidence"])
        e["n_sources"] = len({ev.get("source", "") for ev in e["evidence"]})
        e["strength"] = round(e["n_sources"] + 0.5 * e["n_evidence"], 2)
    return edges, self_loops, dropped_unknown_nodes


def make_evidence_from_edge(edge, etype, detail):
    out = []
    for ev in edge["evidence"][:5]:
        item = {"type": etype, "source": ev.get("source", ""), "file": ev.get("file", ""),
                "pointer": ev.get("pointer", ""), "detail": detail}
        if ev.get("query"):
            item["query"] = ev["query"]
        out.append(item)
    return out


def bfs(seed, direction, max_depth, cap, budget, out_adj, in_adj, clusters, terms):
    dist = {seed: 0}
    tree = {}
    pruned = []
    reason = "depth_reached"
    frontier = [seed]
    depth = 0
    while frontier and depth < max_depth:
        nxt = []
        stop = False
        for u in frontier:
            if direction == "backward":
                pairs = [(e, e["cited"]) for e in out_adj.get(u, [])]
            else:
                pairs = [(e, e["citing"]) for e in in_adj.get(u, [])]
            pairs.sort(key=lambda t: (-t[0]["n_sources"], -L.relevance(terms, work_text(clusters[t[1]])),
                                      -(clusters[t[1]].get("year") or 0), t[1]))
            if len(pairs) > cap:
                pruned.append({"node": u, "direction": direction, "depth": depth, "kept": cap,
                               "dropped": len(pairs) - cap,
                               "dropped_examples": [v for _, v in pairs[cap:cap + 5]]})
                pairs = pairs[:cap]
            for e, v in pairs:
                if v in dist:
                    continue
                if len(dist) >= budget:
                    reason = "budget_reached"
                    stop = True
                    break
                dist[v] = depth + 1
                tree[v] = e
                nxt.append(v)
            if stop:
                break
        if stop:
            break
        frontier = nxt
        depth += 1
        if not frontier:
            reason = "no_more_neighbors"
    if reason == "depth_reached":
        further = False
        for u in frontier:
            adj = out_adj.get(u, []) if direction == "backward" else in_adj.get(u, [])
            dest = "cited" if direction == "backward" else "citing"
            if any(e[dest] not in dist for e in adj):
                further = True
                break
        if not further:
            reason = "no_more_neighbors"
    return dist, tree, pruned, reason


def derive_terms(request, seed_cluster, case_summary):
    terms = []
    for t in request.get("query_terms") or []:
        if isinstance(t, str) and t.strip():
            terms.extend(L.tokenize(t))
    if not terms:
        q = request.get("question") or (case_summary or {}).get("question") or ""
        terms = L.tokenize(str(q))
    if not terms:
        terms = L.tokenize((seed_cluster.get("title") or "") + " " + (seed_cluster.get("abstract") or ""))
    seen, out = set(), []
    for t in terms:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out[:24]


def cluster_summary(c):
    return {
        "work_id": c["work_id"], "primary_id": c.get("primary_id", ""), "ids": c.get("ids", {}),
        "title": c.get("title", ""), "authors": c.get("authors", [])[:10], "year": c.get("year"),
        "venue": c.get("venue", ""), "type": c.get("type", ""), "type_class": c.get("type_class", ""),
        "retracted": bool(c.get("retracted")), "flags": c.get("flags", []),
        "sources": c.get("sources", []),
    }


def missing_fields(c):
    out = []
    if not c.get("title"):
        out.append("title")
    if not c.get("authors"):
        out.append("authors")
    if not c.get("year"):
        out.append("year")
    if not c.get("venue"):
        out.append("venue")
    if not (c.get("ids") or {}).get("doi"):
        out.append("doi")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    identity = L.read_json(w / "identity.json")
    request = L.read_json(w / "request.json") or {}
    raw_edges = L.read_json(w / "raw_edges.json") or {"edges": [], "unknown_direction_links": []}
    collect = L.read_json(w / "collect_report.json") or {}
    case_summary = L.read_json(w / "case_summary.json") or {}
    if not identity or not identity.get("clusters"):
        graph = {"status": "failed", "error": "no works could be recognised from /input; see collect_report.json",
                 "request": request, "nodes": {}, "included": [], "edges": [], "paths": [], "related": [],
                 "coverage": {}, "stopping": {}, "gaps": {"limitations": ["no works recognised"]}}
        L.write_json(w / "graph.json", graph)
        print("TRACE status=failed reason=no_works")
        return 0
    clusters = identity["clusters"]
    r2c = identity["raw_to_cluster"]
    edges, self_loops, dropped_edges = build_edges(raw_edges, r2c)
    out_adj = defaultdict(list)
    in_adj = defaultdict(list)
    for e in edges.values():
        out_adj[e["citing"]].append(e)
        in_adj[e["cited"]].append(e)
    id_index = build_id_index(clusters)

    # ---- seed
    seed_matches = resolve_spec(request.get("seed"), clusters, id_index)
    if not seed_matches:
        # fall back to first detected hint, but never invent a seed
        graph = {"status": "failed", "error": "seed_not_found",
                 "request": request, "nodes": {}, "included": [], "edges": [], "paths": [], "related": [],
                 "coverage": {"n_clusters": len(clusters), "n_edges": len(edges)},
                 "stopping": {}, "gaps": {"limitations": ["seed was not found in the retained graph; no expansion performed"]}}
        L.write_json(w / "graph.json", graph)
        print("TRACE status=failed reason=seed_not_found")
        return 0
    seed = seed_matches[0]["work_id"]
    seed_c = clusters[seed]
    terms = derive_terms(request, seed_c, case_summary)

    dirs = request.get("directions") or ["backward", "forward"]
    depth_req = request.get("depth") or {}
    max_depth_b = int(depth_req.get("backward", 2) if isinstance(depth_req, dict) else 2)
    max_depth_f = int(depth_req.get("forward", 1) if isinstance(depth_req, dict) else 1)
    max_nodes = int(request.get("max_nodes", 80))
    cap = max(1, int(request.get("max_branch", 12)))
    max_related = int(request.get("max_related", 25))

    bwd, bwd_tree, bwd_pruned, bwd_reason, bwd_depth = {}, {}, [], "skipped", 0
    fwd, fwd_tree, fwd_pruned, fwd_reason, fwd_depth = {}, {}, [], "skipped", 0
    if "backward" in dirs:
        bwd, bwd_tree, bwd_pruned, bwd_reason = bfs(seed, "backward", max_depth_b, cap, max_nodes, out_adj, in_adj, clusters, terms)
        bwd_depth = max(bwd.values()) if bwd else 0
    if "forward" in dirs:
        used = len(set(bwd) | {seed})
        budget_f = max(1, max_nodes - used)
        fwd, fwd_tree, fwd_pruned, fwd_reason = bfs(seed, "forward", max_depth_f, cap, budget_f, out_adj, in_adj, clusters, terms)
        fwd_depth = max(fwd.values()) if fwd else 0
    traced = set(bwd) | set(fwd) | {seed}

    # ---- related discovery
    seed_refs = {e["cited"] for e in out_adj.get(seed, [])}
    seed_citers = {e["citing"] for e in in_adj.get(seed, [])}
    seed_surnames = {L.surname(a) for a in seed_c.get("authors", []) if L.surname(a)}
    related_all = []
    for cid, c in clusters.items():
        if cid in traced:
            continue
        out_targets = {e["cited"] for e in out_adj.get(cid, [])}
        in_sources = {e["citing"] for e in in_adj.get(cid, [])}
        shared_refs = sorted(seed_refs & out_targets)
        shared_citers = sorted(seed_citers & in_sources)
        surnames = {L.surname(a) for a in c.get("authors", []) if L.surname(a)}
        shared_authors = sorted(seed_surnames & surnames)
        same_venue = bool(seed_c.get("venue") and c.get("venue")
                          and L.norm_title(seed_c["venue"]) == L.norm_title(c["venue"]))
        topic = L.relevance(terms, work_text(c))
        linked = (out_targets | in_sources) & (traced - {seed})
        score = (2.0 * len(shared_refs) + 2.0 * len(shared_citers) + 1.5 * len(shared_authors)
                 + (0.5 if same_venue else 0.0) + 2.0 * topic + 0.25 * len(linked))
        graph_signal = bool(shared_refs or shared_citers or shared_authors or linked)
        if not graph_signal and topic < 0.5:
            continue
        if score < 1.0:
            continue
        related_all.append({
            "work_id": cid, "score": round(score, 3), "topic_only": not graph_signal,
            "signals": {
                "shared_references": shared_refs, "co_cited_by": shared_citers,
                "shared_authors": shared_authors, "same_venue": same_venue,
                "topic_overlap": round(topic, 3), "links_to_traced": sorted(linked),
            },
        })
    related_all.sort(key=lambda x: (-x["score"], x["work_id"]))
    related = related_all[:max_related]
    related_ids = {r["work_id"] for r in related}

    # ---- build node records
    nodes = {}

    def node_evidence_traced(cid):
        ev = []
        if cid == seed:
            for s in seed_c.get("sources", [])[:5]:
                ev.append({"type": "seed-record", "source": s.get("source", ""), "file": s.get("file", ""),
                           "pointer": s.get("pointer", ""), "detail": "seed work record"})
            return ev
        tree = bwd_tree.get(cid) or fwd_tree.get(cid)
        if tree:
            direction = "backward" if cid in bwd_tree else "forward"
            if direction == "backward":
                detail = "%s cites %s (reference)" % (clusters[tree["citing"]].get("title") or tree["citing"],
                                                      clusters[tree["cited"]].get("title") or tree["cited"])
            else:
                detail = "%s cites %s (forward citation)" % (clusters[tree["citing"]].get("title") or tree["citing"],
                                                              clusters[tree["cited"]].get("title") or tree["cited"])
            ev.extend(make_evidence_from_edge(tree, "citation-edge", detail))
        # extra edges to seed/traced (up to 2) for corroboration
        for e in (out_adj.get(cid, []) + in_adj.get(cid, [])):
            other = e["cited"] if e["citing"] == cid else e["citing"]
            if other == seed and e is not (bwd_tree.get(cid) or fwd_tree.get(cid)):
                ev.extend(make_evidence_from_edge(e, "citation-edge", "additional citation edge to seed"))
                break
        return ev

    def node_evidence_related(cid):
        info = next(r for r in related if r["work_id"] == cid)
        sig = info["signals"]
        ev = []
        for rid in sig["shared_references"][:3]:
            for e in out_adj.get(cid, []):
                if e["cited"] == rid:
                    ev.extend(make_evidence_from_edge(
                        e, "bibliographic-coupling", "shares reference %s with seed" % rid))
                    break
        for citer in sig["co_cited_by"][:3]:
            e = edges.get((citer, seed))
            if e:
                ev.extend(make_evidence_from_edge(
                    e, "co-citation", "co-cited with seed by work %s" % citer))
                break
            e2 = edges.get((citer, cid))
            if e2:
                ev.extend(make_evidence_from_edge(e2, "co-citation", "co-cited with seed by work %s" % citer))
                break
        if sig["shared_authors"]:
            ev.append({"type": "author-overlap", "source": "identity.json",
                       "detail": "shared author surname(s): " + ", ".join(sig["shared_authors"][:5])})
        if sig["links_to_traced"]:
            for other in sig["links_to_traced"][:2]:
                for e in (out_adj.get(cid, []) + in_adj.get(cid, [])):
                    if other in (e["citing"], e["cited"]):
                        ev.extend(make_evidence_from_edge(
                            e, "citation-edge", "citation edge to traced work %s (not on seed's traced path)" % other))
                        break
        if not ev:
            ev.append({"type": "topic-overlap", "source": "request.query_terms",
                       "detail": "title/abstract overlaps query terms (score %.2f)" % sig["topic_overlap"]})
        return ev

    for cid, c in clusters.items():
        if cid == seed:
            relation = "seed"
        elif cid in bwd and cid in fwd:
            relation = "both"
        elif cid in bwd:
            relation = "backward"
        elif cid in fwd:
            relation = "forward"
        elif cid in related_ids:
            relation = "related"
        else:
            continue
        info = {"work_id": cid, "relation": relation,
                "hops": {"backward": bwd.get(cid), "forward": fwd.get(cid)}}
        if relation in ("seed", "backward", "forward", "both"):
            hop = min([h for h in (bwd.get(cid), fwd.get(cid)) if h is not None] or [0])
            if relation == "seed":
                tier = "seed"
                reasons = ["seed work"]
                score = 10.0
            else:
                tier = "core" if hop <= 1 else ("relevant" if hop == 2 else "peripheral")
                reasons = []
                if cid in bwd:
                    parent = clusters[bwd_tree[cid]["citing"]].get("primary_id") or bwd_tree[cid]["citing"]
                    if cid in bwd_tree:
                        p = clusters[bwd_tree[cid]["citing"]].get("title") or bwd_tree[cid]["citing"]
                        reasons.append("backward hop %d: cited in the reference list of %s" % (bwd[cid], p))
                    _ = parent
                if cid in fwd:
                    if cid in fwd_tree:
                        p = clusters[fwd_tree[cid]["cited"]].get("title") or fwd_tree[cid]["cited"]
                        reasons.append("forward hop %d: cites %s" % (fwd[cid], p))
                score = round(1.0 / max(1, hop) + 2.0 * L.relevance(terms, work_text(c)), 3)
            info["tier"] = tier
            info["score"] = score
            info["reasons"] = reasons
            info["evidence"] = node_evidence_traced(cid)
        else:
            rinfo = next(r for r in related if r["work_id"] == cid)
            sig = rinfo["signals"]
            tier = "relevant" if (sig["shared_references"] or sig["co_cited_by"]) and rinfo["score"] >= 2 else "peripheral"
            reasons = []
            if sig["shared_references"]:
                reasons.append("shares %d reference(s) with seed (bibliographic coupling)" % len(sig["shared_references"]))
            if sig["co_cited_by"]:
                reasons.append("co-cited with seed by %d work(s)" % len(sig["co_cited_by"]))
            if sig["shared_authors"]:
                reasons.append("shared author surname(s): " + ", ".join(sig["shared_authors"][:4]))
            if sig["same_venue"]:
                reasons.append("same venue as seed")
            if sig["topic_overlap"] >= 0.3:
                reasons.append("title/abstract overlaps query terms (%.2f)" % sig["topic_overlap"])
            if sig["links_to_traced"]:
                reasons.append("citation edge to %d traced work(s) outside the traced path" % len(sig["links_to_traced"]))
            info.update({"tier": tier, "score": rinfo["score"], "reasons": reasons,
                         "signals": sig, "topic_only": rinfo["topic_only"],
                         "evidence": node_evidence_related(cid)})
        full = cluster_summary(c)
        full.update(info)
        full["missing_fields"] = missing_fields(c)
        if c.get("flags"):
            full["flags"] = sorted(set(c.get("flags", []) + (["topic_only"] if info.get("topic_only") else [])))
        else:
            full["flags"] = ["topic_only"] if info.get("topic_only") else []
        if len(c.get("raw_ids", [])) > 1:
            full["evidence"].append({
                "type": "identity-merge", "source": "identity.json",
                "detail": "merged %d records as versions of one work" % len(c["raw_ids"]),
            })
        nodes[cid] = full

    # ---- ordering
    def order_key(cid):
        n = nodes[cid]
        if n["relation"] == "seed":
            return (0, 0, 0, cid)
        if n["relation"] in ("backward", "both"):
            return (1, n["hops"]["backward"] if n["hops"]["backward"] is not None else 99, -n["score"], cid)
        if n["relation"] == "forward":
            return (2, n["hops"]["forward"] if n["hops"]["forward"] is not None else 99, -n["score"], cid)
        return (3, 0, -n["score"], cid)

    included = sorted(nodes.keys(), key=order_key)

    # ---- paths
    adj_und = defaultdict(set)
    hop_edges = {}
    for e in edges.values():
        a, b = e["citing"], e["cited"]
        adj_und[a].add(b)
        adj_und[b].add(a)
        hop_edges[(a, b)] = e
    targets_req = request.get("targets") or []
    paths = []
    unresolved = []
    for tspec in targets_req:
        matches = resolve_spec(tspec, clusters, id_index)
        if not matches:
            paths.append({"target": tspec, "status": "not_found"})
            unresolved.append({"target": tspec, "reason": "no work in the retained graph matches this target"})
            continue
        target = matches[0]["work_id"]
        # undirected BFS over all cluster edges
        prev = {seed: None}
        q = deque([seed])
        while q:
            u = q.popleft()
            if u == target:
                break
            for v in sorted(adj_und.get(u, [])):
                if v not in prev:
                    prev[v] = u
                    q.append(v)
        if target not in prev:
            paths.append({
                "target": tspec, "status": "not_connected", "target_work_id": target,
                "target_title": clusters[target].get("title", ""),
                "note": "no citation path in the retained graph; see related-work signals for non-citation evidence",
            })
            continue
        chain = []
        cur = target
        while prev[cur] is not None:
            chain.append((prev[cur], cur))
            cur = prev[cur]
        chain.reverse()
        hops = []
        for u, v in chain:
            if (u, v) in hop_edges:
                e = hop_edges[(u, v)]
                cites = "from cites to"
            else:
                e = hop_edges[(v, u)]
                cites = "to cites from"
            hops.append({
                "from": u, "to": v,
                "from_title": clusters[u].get("title", ""), "to_title": clusters[v].get("title", ""),
                "cites": cites, "edge_relation": "cites", "strength": e["n_sources"],
                "sources": [{"source": ev.get("source", ""), "file": ev.get("file", ""),
                             "pointer": ev.get("pointer", ""), "context": ev.get("query", "")}
                            for ev in e["evidence"][:5]],
            })
        if len(hops) == 1:
            ptype = "direct-reference" if hops[0]["cites"] == "from cites to" else "direct-citation"
        elif all(h["cites"] == "from cites to" for h in hops):
            ptype = "backward-chain"
        elif all(h["cites"] == "to cites from" for h in hops):
            ptype = "forward-chain"
        else:
            ptype = "mixed-chain"
        paths.append({
            "target": tspec, "status": "found", "target_work_id": target,
            "target_title": clusters[target].get("title", ""),
            "target_primary_id": clusters[target].get("primary_id", ""),
            "n_hops": len(hops), "path_type": ptype, "connected": True,
            "hops": hops,
            "explanation": ("seed %s target through %d citation hop(s) (%s)" % (
                "cites" if ptype == "backward-chain" else ("is cited by" if ptype == "forward-chain" else "is linked to"),
                len(hops), ptype)),
        })

    # ---- coverage / stopping / gaps
    frontier = []
    for cid, hop in list(bwd.items()) + list(fwd.items()):
        pass
    max_b = max(bwd.values()) if bwd else 0
    max_f = max(fwd.values()) if fwd else 0
    for cid, hop in bwd.items():
        if hop == max_b and bwd_reason == "depth_reached":
            more = [e["cited"] for e in out_adj.get(cid, []) if e["cited"] not in traced]
            if more:
                frontier.append({"work_id": cid, "title": clusters[cid].get("title", ""),
                                 "direction": "backward", "next_neighbors": len(more)})
    for cid, hop in fwd.items():
        if hop == max_f and fwd_reason == "depth_reached":
            more = [e["citing"] for e in in_adj.get(cid, []) if e["citing"] not in traced]
            if more:
                frontier.append({"work_id": cid, "title": clusters[cid].get("title", ""),
                                 "direction": "forward", "next_neighbors": len(more)})

    retracted = [{"work_id": cid, "title": c.get("title", ""),
                  "relation": nodes[cid]["relation"] if cid in nodes else "not_in_result",
                  "flags": c.get("flags", [])}
                 for cid, c in clusters.items() if c.get("retracted") or "corrected" in c.get("flags", [])]
    missing = []
    for cid in included:
        if nodes[cid].get("missing_fields"):
            missing.append({"work_id": cid, "title": nodes[cid].get("title", ""),
                            "missing": nodes[cid]["missing_fields"],
                            "relation": nodes[cid]["relation"]})
    unknown_links = raw_edges.get("unknown_direction_links", [])
    sources_without_records = [f["file"] for f in collect.get("files", [])
                               if f.get("works_added", 0) == 0 and f.get("edges_added", 0) == 0]
    coverage = {
        "files_scanned": collect.get("counts", {}).get("files_scanned", 0),
        "n_raw_works": identity.get("n_raw", 0),
        "n_clusters": len(clusters),
        "n_edges": len(edges),
        "self_loop_edges_dropped": self_loops,
        "edges_with_unknown_cluster": dropped_edges,
        "n_queries": collect.get("counts", {}).get("queries", 0),
        "sources": collect.get("sources", []),
        "has_reference_lists": len(out_adj.get(seed, [])) > 0,
        "has_forward_records": len(in_adj.get(seed, [])) > 0,
        "unknown_direction_links": len(unknown_links),
        "ambiguous_identities": len(identity.get("ambiguities", [])),
        "n_traced": len(traced),
        "n_related_included": len(related),
    }
    stopping = {
        "backward": {"requested_depth": max_depth_b, "reached_depth": bwd_depth, "nodes": len(bwd),
                     "reason": bwd_reason, "budget": max_nodes, "max_branch": cap},
        "forward": {"requested_depth": max_depth_f, "reached_depth": fwd_depth, "nodes": len(fwd),
                    "reason": fwd_reason, "budget": max_nodes, "max_branch": cap},
        "related": {"evaluated": len(related_all), "included": len(related), "max_related": max_related,
                    "cutoff_score": related[-1]["score"] if related else None,
                    "criterion": "score>=1.0 and (shared reference/citer/author/citation link OR topic overlap>=0.5)"},
    }
    gaps = {
        "unresolved_targets": unresolved,
        "frontier": frontier[:30],
        "pruned_edges": (bwd_pruned + fwd_pruned)[:30],
        "pruned_total": len(bwd_pruned) + len(fwd_pruned),
        "ambiguous_identities": identity.get("ambiguities", []),
        "retracted_or_corrected": retracted[:50],
        "missing_metadata": missing[:50],
        "sources_without_records": sources_without_records,
        "unknown_direction_links": unknown_links[:20],
        "limitations": [
            "Only the retained snapshot in /input was analysed; no live database coverage is claimed.",
            "Citation direction follows the source field semantics of the retained records; " +
            "%d undirected link record(s) were excluded from traversal." % len(unknown_links),
            "Absence from the snapshot is not evidence that a citation does not exist.",
        ],
    }
    status = "ok" if seed_matches and len(edges) > 0 else "partial"
    graph = {
        "status": status, "case_id": request.get("case_id") or case_summary.get("case_id") or "",
        "request": request, "seed": cluster_summary(seed_c),
        "seed_candidates": seed_matches[:5],
        "nodes": nodes, "included": included,
        "related": related, "related_all": related_all[:60],
        "edges": sorted(edges.values(), key=lambda e: (-e["strength"], e["citing"], e["cited"])),
        "paths": paths, "coverage": coverage, "stopping": stopping, "gaps": gaps,
        "terms": terms,
    }
    L.write_json(w / "graph.json", graph)
    nb = sum(1 for c in nodes.values() if c["relation"] in ("backward", "both"))
    nf = sum(1 for c in nodes.values() if c["relation"] in ("forward", "both"))
    print("TRACE status=%s seed=%s backward=%d forward=%d related=%d edges=%d paths=%d" % (
        status, seed, nb, nf, len(related), len(edges),
        sum(1 for p in paths if p.get("status") == "found")))
    if status != "ok":
        print("TRACE_NOTE status=%s: %s" % (status, "seed resolved" if seed_matches else "seed not resolved"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
