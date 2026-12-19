#!/usr/bin/env python3
"""Datasette HTTP client (stdlib urllib only): probe, paginated fetch, filter, CSV, HTML.

Every HTTP attempt is appended to work/http_trace.jsonl with URL, status, content type,
byte count, sha256, elapsed time, retry attempt and failure kind (timeout, auth_required,
permission_denied, not_found, cross_origin_redirect, http_error, invalid_json ...).
Cross-origin redirects are refused by default and recorded.

Subcommands:
  probe --base-url URL --work W [--timeout 10] [--retries 1]
  fetch --base-url URL --database DB --table T --work W [--out W/http] [--filter k=v]...
        [--size 50] [--max-pages 50] [--timeout 10] [--retries 1] [--no-csv] [--no-html]
"""
from __future__ import annotations

import csv
import io
import json
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (append_jsonl, backoff_sleep, ensure_dir, now_iso, opt_list, parse_args,  # noqa: E402
                    read_json, read_jsonl, sha256_bytes, write_json, write_text)


class CrossOriginRedirect(Exception):
    def __init__(self, status, location):
        super().__init__("cross-origin redirect (%s) to %s" % (status, location))
        self.status = status
        self.location = location


def origin_of(url):
    p = urllib.parse.urlsplit(url)
    scheme = p.scheme.lower()
    port = p.port or (443 if scheme == "https" else 80)
    return scheme, (p.hostname or "").lower(), port


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for k, v in attrs:
                if k == "href" and v:
                    self.hrefs.append(v)


class HttpClient:
    def __init__(self, base_url, work, timeout=10.0, retries=1, allow_cross_origin=False):
        self.base_url = base_url.rstrip("/") + "/"
        self.base_origin = origin_of(base_url)
        self.work = Path(work)
        self.trace_path = self.work / "http_trace.jsonl"
        self.timeout = float(timeout)
        self.retries = int(retries)
        self.allow_cross_origin = bool(allow_cross_origin)
        existing = read_jsonl(self.trace_path)
        self.counter = len(existing)
        self.order = len(existing)
        self.failures = []

    def _same_origin(self, url):
        return origin_of(url) == self.base_origin

    def build_url(self, path="", params=None):
        if path.startswith("http://") or path.startswith("https://"):
            url = path
        else:
            base = urllib.parse.urlsplit(self.base_url)
            prefix = base.path.rstrip("/")
            rel = "/" + path.lstrip("/") if path else "/"
            url = urllib.parse.urlunsplit((base.scheme, base.netloc, prefix + rel, "", ""))
        if params:
            q = urllib.parse.urlencode(params, doseq=True)
            url = url + ("&" if "?" in url else "?") + q
        return url

    def request(self, path="", params=None, label="", retry_ok=True):
        url = self.build_url(path, params)
        last = None
        attempts = self.retries + 1
        for attempt in range(1, attempts + 1):
            last = self._once(url, attempt, label)
            if last["ok"]:
                return last
            if last["kind"] in ("auth_required", "permission_denied", "not_found",
                                "cross_origin_redirect", "blocked_scheme", "invalid_url"):
                return last
            if attempt < attempts and retry_ok:
                backoff_sleep(0.15 * attempt)
                continue
            break
        return last

    def _record(self, rec):
        self.counter += 1
        self.order += 1
        rec["step_id"] = "http_%04d" % self.counter
        rec["step_order"] = self.order
        rec["phase"] = "http"
        rec.setdefault("timestamp", now_iso())
        append_jsonl(self.trace_path, [rec])
        if not rec.get("ok"):
            self.failures.append(rec)

    def _once(self, url, attempt, label):
        started = time.time()
        base = {"action": "GET", "url": url, "attempt": attempt, "label": label,
                "timestamp": now_iso()}
        scheme = urllib.parse.urlsplit(url).scheme.lower()
        if scheme not in ("http", "https"):
            rec = dict(base, ok=False, kind="blocked_scheme", status=None,
                       error="only http/https supported", elapsed_ms=0, bytes=0, sha256="")
            self._record(rec)
            return rec
        if not self.allow_cross_origin and not self._same_origin(url):
            rec = dict(base, ok=False, kind="cross_origin_redirect", status=None,
                       error="URL origin differs from base URL; refused", elapsed_ms=0,
                       bytes=0, sha256="")
            self._record(rec)
            return rec
        redirects = []
        client = self

        class _Redirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                absurl = urllib.parse.urljoin(req.full_url, newurl)
                if not client.allow_cross_origin and not client._same_origin(absurl):
                    raise CrossOriginRedirect(code, absurl)
                redirects.append({"from": req.full_url, "to": absurl, "status": code})
                return super().redirect_request(req, fp, code, msg, headers, absurl)

        opener = urllib.request.build_opener(_Redirect())
        req = urllib.request.Request(url, headers={
            "User-Agent": "research-workflow-automation/1.0 (stdlib urllib)",
            "Accept": "application/json, text/csv, text/html;q=0.9, */*;q=0.5"})
        status = None
        headers = {}
        body = b""
        kind = "ok"
        error = ""
        try:
            with opener.open(req, timeout=self.timeout) as resp:
                status = getattr(resp, "status", 200)
                headers = {k.lower(): v for k, v in resp.headers.items()}
                body = resp.read()
                final_url = resp.geturl()
        except CrossOriginRedirect as exc:
            status, kind = exc.status, "cross_origin_redirect"
            error = str(exc)
            final_url = exc.location or url
        except urllib.error.HTTPError as exc:
            status = exc.code
            headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
            try:
                body = exc.read()
            except Exception:
                body = b""
            final_url = exc.geturl() if hasattr(exc, "geturl") else url
            if status in (401, 403):
                kind = "auth_required" if status == 401 else "permission_denied"
            elif status == 404:
                kind = "not_found"
            elif status == 429:
                kind = "rate_limited"
            elif status >= 500:
                kind = "http_error"
            else:
                kind = "http_error"
            error = "HTTP %s" % status
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
                kind = "timeout"
            elif isinstance(reason, ConnectionRefusedError) or "refused" in str(reason).lower():
                kind = "connection_refused"
            else:
                kind = "network_error"
            error = "%s" % (reason,)
            final_url = url
        except (socket.timeout, TimeoutError):
            kind = "timeout"
            error = "request timed out after %ss" % self.timeout
            final_url = url
        except Exception as exc:  # malformed URL, TLS, etc.
            kind = "network_error"
            error = "%s: %s" % (type(exc).__name__, exc)
            final_url = url
        elapsed_ms = int((time.time() - started) * 1000)
        rec = dict(base, ok=(kind == "ok"), kind=kind, status=status, error=error,
                   content_type=headers.get("content-type", ""), bytes=len(body),
                   sha256=sha256_bytes(body) if body else "", elapsed_ms=elapsed_ms,
                   final_url=final_url, redirects=redirects)
        if kind == "ok" and status and status >= 400:
            rec["ok"] = False
            rec["kind"] = "http_error"
        self._record(rec)
        rec = dict(rec)
        rec["body"] = body
        rec["text"] = body.decode("utf-8", "replace") if body else ""
        return rec


def extract_records(data):
    """Datasette JSON -> (records, columns, next_ref)."""
    if isinstance(data, list):
        return data, None, None
    if not isinstance(data, dict):
        return [], None, None
    rows = data.get("rows")
    cols = data.get("columns")
    if not isinstance(rows, list):
        rows = []
    if rows and isinstance(rows[0], dict):
        records = rows
        if not cols:
            cols = list(rows[0].keys())
    elif cols:
        records = []
        for r in rows:
            if isinstance(r, list):
                records.append({c: (r[i] if i < len(r) else None) for i, c in enumerate(cols)})
            elif isinstance(r, dict):
                records.append(r)
    else:
        records = []
    nxt = data.get("next_url")
    if not nxt and data.get("next") is not None:
        nxt = {"__next_token__": data.get("next")}
    return records, cols, nxt


def next_url_from(current_url, nxt):
    if isinstance(nxt, str):
        return urllib.parse.urljoin(current_url, nxt)
    if isinstance(nxt, dict) and "__next_token__" in nxt:
        p = urllib.parse.urlsplit(current_url)
        q = urllib.parse.parse_qsl(p.query, keep_blank_values=True)
        q = [(k, v) for k, v in q if k != "_next"]
        q.append(("_next", str(nxt["__next_token__"])))
        return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(q), ""))
    return None


def cmd_probe(opts):
    base_url = opts.get("base-url") or opts.get("base_url")
    work = ensure_dir(opts.get("work", "/app/work"))
    if not base_url:
        print("ERROR --base-url required")
        return 2
    client = HttpClient(base_url, work, timeout=opts.get("timeout", 10),
                        retries=int(opts.get("retries", 1)))
    root = client.request("", label="root")
    result = {"base_url": base_url, "root_ok": root["ok"], "root_kind": root["kind"],
              "root_status": root["status"], "databases": [], "versions": None,
              "failures": []}
    if root["ok"]:
        write_text(work / "datasette_root.html", root["text"])
        parser = LinkParser()
        try:
            parser.feed(root["text"])
        except Exception:
            pass
        dbs = []
        for href in parser.hrefs:
            p = urllib.parse.urlsplit(href)
            if p.scheme or p.netloc:
                continue
            segs = [s for s in p.path.split("/") if s]
            if not segs or segs[0] in ("-", "static", "changelog", "docs"):
                continue
            if len(segs) == 1 and segs[0] not in dbs:
                dbs.append(segs[0])
        for db in dbs[:8]:
            dr = client.request("%s" % urllib.parse.quote(db), label="database page")
            tables = []
            if dr["ok"]:
                lp = LinkParser()
                try:
                    lp.feed(dr["text"])
                except Exception:
                    pass
                for href in lp.hrefs:
                    p = urllib.parse.urlsplit(href)
                    segs = [s for s in p.path.split("/") if s]
                    if len(segs) == 2 and segs[0] == db and "." not in segs[1] and segs[1] != "-":
                        if segs[1] not in tables:
                            tables.append(segs[1])
            result["databases"].append({"name": db, "page_ok": dr["ok"], "tables": tables})
    ver = client.request("-/versions.json", label="versions")
    if ver["ok"]:
        try:
            result["versions"] = json.loads(ver["text"])
        except Exception:
            result["versions"] = {"raw": ver["text"][:500]}
    result["failures"] = [{"kind": f.get("kind"), "url": f.get("url"), "status": f.get("status"),
                           "error": f.get("error")} for f in client.failures]
    for db in result["databases"]:
        # also try JSON metadata endpoint (optional)
        jr = client.request(urllib.parse.quote(db["name"]) + ".json", label="database json")
        db["json_ok"] = jr["ok"]
        if jr["ok"]:
            try:
                db["json"] = json.loads(jr["text"])
            except Exception:
                db["json"] = None
    write_json(work / "datasette_probe.json", result)
    print("PROBE root_ok=%s databases=%d versions=%s failures=%d" % (
        result["root_ok"], len(result["databases"]), "yes" if result["versions"] else "no",
        len(result["failures"])))
    for db in result["databases"]:
        print("  db %s tables=%s" % (db["name"], ",".join(db["tables"]) or "-"))
    for f in result["failures"]:
        print("  FAIL %s %s %s" % (f["kind"], f["status"], f["url"]))
    return 0


def cmd_fetch(opts):
    base_url = opts.get("base-url") or opts.get("base_url")
    work = ensure_dir(opts.get("work", "/app/work"))
    database = opts.get("database")
    table = opts.get("table")
    if not (base_url and database and table):
        print("ERROR --base-url, --database and --table are required")
        return 2
    out = ensure_dir(opts.get("out") or (work / "http"))
    raw_dir = ensure_dir(out / "raw")
    timeout = opts.get("timeout", 10)
    retries = int(opts.get("retries", 1))
    size = int(opts.get("size", 50))
    max_pages = int(opts.get("max-pages", 50))
    client = HttpClient(base_url, work, timeout=timeout, retries=retries)
    filters = {}
    for f in opt_list(opts, "filter") + opt_list(opts, "param"):
        if "=" in f:
            k, v = f.split("=", 1)
            filters[k] = v
    dbq = urllib.parse.quote(database, safe="")
    tq = urllib.parse.quote(table, safe="")
    params = dict(filters)
    params["_size"] = str(size)

    summary = {"base_url": base_url, "database": database, "table": table,
               "filters": filters, "size": size, "pages": [], "rows": 0, "columns": [],
               "partial": False, "schema_changes": [], "failures": [],
               "csv": None, "html": None, "records_file": None}
    records, columns_all = [], []
    url = client.build_url("%s/%s.json" % (dbq, tq), params)
    seen = set()
    page_no = 0
    page_ok = True
    while url and page_no < max_pages:
        if url in seen:
            summary["failures"].append({"kind": "pagination_loop", "url": url,
                                        "error": "next_url repeated"})
            break
        seen.add(url)
        res = client.request(url, label="table json page")
        if not res["ok"]:
            summary["failures"].append({"kind": res["kind"], "url": url, "status": res["status"],
                                        "error": res["error"]})
            page_ok = False
            summary["partial"] = page_no > 0
            break
        try:
            data = json.loads(res["text"])
        except Exception as exc:
            summary["failures"].append({"kind": "invalid_json", "url": url,
                                        "error": str(exc)[:200]})
            page_ok = False
            summary["partial"] = page_no > 0
            break
        recs, cols, nxt = extract_records(data)
        page_no += 1
        (raw_dir / ("page_%03d.json" % page_no)).write_text(res["text"], encoding="utf-8")
        if page_no == 1:
            columns_all = list(cols or (list(recs[0].keys()) if recs else []))
            summary["columns"] = columns_all
        else:
            cols2 = list(cols or (list(recs[0].keys()) if recs else []))
            if cols2 and cols2 != columns_all:
                summary["schema_changes"].append({"page": page_no, "before": columns_all,
                                                  "after": cols2})
                for c in cols2:
                    if c not in columns_all:
                        columns_all.append(c)
        records.extend(recs)
        summary["pages"].append({"page": page_no, "url": res["final_url"] or url,
                                 "status": res["status"], "rows": len(recs),
                                 "sha256": res["sha256"], "bytes": res["bytes"],
                                 "next": bool(nxt)})
        url = next_url_from(url, nxt) if nxt else None
    summary["rows"] = len(records)
    write_json(out / "records.json", {
        "database": database, "table": table, "filters": filters,
        "columns": columns_all, "rows": records, "row_count": len(records),
        "pages": summary["pages"], "partial": summary["partial"],
        "schema_changes": summary["schema_changes"], "failures": summary["failures"],
    })
    summary["records_file"] = str(out / "records.json")

    # ---- CSV endpoint (same filters; full export)
    if not opts.get("no-csv"):
        csv_params = dict(filters)
        csv_params["_size"] = "max"
        cres = client.request("%s/%s.csv" % (dbq, tq), csv_params, label="table csv")
        if cres["ok"]:
            (out / "table.csv").write_text(cres["text"], encoding="utf-8")
            try:
                n = sum(1 for _ in csv.reader(io.StringIO(cres["text"])) ) - 1
            except Exception:
                n = None
            summary["csv"] = {"ok": True, "rows": n, "sha256": cres["sha256"],
                              "bytes": cres["bytes"], "file": "table.csv"}
        else:
            summary["failures"].append({"kind": cres["kind"], "url": cres["url"],
                                        "status": cres["status"], "error": cres["error"]})
            # fallback: generate CSV from fetched records
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=columns_all, extrasaction="ignore")
            writer.writeheader()
            for r in records:
                writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in columns_all})
            (out / "table.csv").write_text(buf.getvalue(), encoding="utf-8")
            summary["csv"] = {"ok": False, "fallback": "csv generated from fetched JSON records",
                              "rows": len(records), "file": "table.csv"}

    # ---- HTML page (first page, with filters)
    if not opts.get("no-html"):
        html_params = dict(filters)
        html_params["_size"] = str(min(size, 10))
        hres = client.request("%s/%s" % (dbq, tq), html_params, label="table html")
        if hres["ok"]:
            write_text(out / "page_001.html", hres["text"])
            summary["html"] = {"ok": True, "has_table": ("<table" in hres["text"].lower()),
                               "has_tr": ("<tr" in hres["text"].lower()),
                               "sha256": hres["sha256"], "bytes": hres["bytes"],
                               "file": "page_001.html"}
        else:
            summary["failures"].append({"kind": hres["kind"], "url": hres["url"],
                                        "status": hres["status"], "error": hres["error"]})
            summary["html"] = {"ok": False, "kind": hres["kind"]}

    summary["http_failures_total"] = len(client.failures)
    write_json(out / "fetch_summary.json", summary)
    # merge into work-level index for finalize
    index_path = work / "http_fetches.json"
    index = read_json(index_path, {}) or {}
    key = "%s.%s" % (database, table)
    if filters:
        key += "[" + "&".join("%s=%s" % (k, filters[k]) for k in sorted(filters)) + "]"
    if key in index:
        key += "@" + Path(out).name
    index[key] = {"database": database, "table": table, "filters": filters,
                  "rows": summary["rows"], "pages": len(summary["pages"]),
                  "partial": summary["partial"], "csv": summary["csv"], "html": summary["html"],
                  "failures": summary["failures"], "out": str(out),
                  "columns": summary["columns"], "records_file": summary["records_file"]}
    write_json(index_path, index)
    print("FETCH %s.%s pages=%d rows=%d csv=%s html=%s schema_changes=%d failures=%d" % (
        database, table, len(summary["pages"]), summary["rows"],
        "ok" if (summary["csv"] or {}).get("ok") else "no",
        "ok" if (summary["html"] or {}).get("ok") else "no",
        len(summary["schema_changes"]), len(summary["failures"])))
    for f in summary["failures"]:
        print("  FAIL %s %s %s" % (f.get("kind"), f.get("status"), f.get("url")))
    return 0


def main():
    opts, pos = parse_args()
    cmd = opts.get("command") or (pos[0] if pos else "")
    if not cmd and pos:
        cmd = pos[0]
    if cmd == "probe":
        return cmd_probe(opts)
    if cmd == "fetch":
        return cmd_fetch(opts)
    # allow invocation without explicit subcommand: infer from args
    if opts.get("table"):
        return cmd_fetch(opts)
    if opts.get("base-url") or opts.get("base_url"):
        return cmd_probe(opts)
    print("usage: datasette_client.py probe|fetch --base-url URL ...")
    return 2


if __name__ == "__main__":
    sys.exit(main())
