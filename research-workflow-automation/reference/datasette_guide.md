# Datasette HTTP guide (organizer-local service)

The task requires real HTTP access to a local Datasette target: **pagination, filter, CSV and
HTML**. The client in `scripts/datasette_client.py` uses only `urllib` and records every
attempt. Base URLs come from `case.json`/`task.md` (`discover_input.py` lists them). Never
substitute live external services or a different scientific-space endpoint; never follow a
redirect to another origin.

## Endpoints used

| Purpose | Request | Notes |
|---|---|---|
| root discovery | `GET /` | HTML links to databases (`/db`) |
| versions | `GET /-/versions.json` | optional version evidence |
| database metadata | `GET /db.json` | optional; if 404 ignore |
| paginated rows | `GET /db/table.json?_size=N&_next=…` | Datasette returns `columns`, `rows` (arrays), `next`, `next_url`; client normalizes to objects and follows `next_url` (or builds `_next` from `next`) |
| filter | `GET /db/table.json?col__exact=v&…` | `--filter "col__exact=value"`, `--filter "col__contains=value"`, `--filter "q=text"`; all filters are preserved on every next page |
| CSV export | `GET /db/table.csv?filters&_size=max` | full export, saved as `table.csv`; if the endpoint fails, a fallback CSV from fetched JSON is written and marked `ok:false, fallback:…` |
| HTML view | `GET /db/table?_size=10&filters` | saved as `page_001.html`; check `<table>`/`<tr>` present |

`/db/table.json` may return rows as objects (`_shape=objects`) or arrays with `columns`; the
client handles both. `next_url` is authoritative when present; the client refuses to loop on
a repeated URL (`pagination_loop`). Page size on a test server may be capped below
`--size`; always trust `next`/`next_url` and the reported page count.

## What `fetch` writes

Under `--out` (default `work/http`):

- `raw/page_001.json`, `raw/page_002.json`, … exact response bodies;
- `records.json` `{database, table, filters, columns, rows, row_count, pages, partial, schema_changes, failures}`;
- `table.csv`, `page_001.html`;
- `fetch_summary.json` with per-page `url/status/rows/sha256/bytes/next`, CSV/HTML status, filters, failures.

Plus an entry in `work/http_fetches.json` keyed `db.table[filter=value]` and every request in
`work/http_trace.jsonl` (`step_id`, `url`, `status`, `ok`, `kind`, `bytes`, `sha256`,
`elapsed_ms`, `attempt`, `redirects`).

## Required evidence for the task

- **Pagination**: `pages` length ≥ 2 for a table with more rows than page size; all pages
  recorded with their URLs and hashes; `partial:false`.
- **Filter**: run at least one filtered fetch; verify returned rows satisfy the filter and
  the filtered count is smaller/equal; preserve the filter in the report (`workflow_result`
  `http.fetches`).
- **CSV**: `csv.ok == true` and `csv.rows` equals the full filtered row count (or the fetch
  total for no filter); note fallback if the endpoint is missing.
- **HTML**: `html.ok == true`, `html.has_table == true`; keep the HTML snapshot hash.
- **Versions / root**: saved in `datasette_probe.json` (`probe` also discovers database and
  table names from HTML links).

## Failure modes and expected handling

| Situation | Client result `kind` | Handling |
|---|---|---|
| root/any HTTP 401 | `auth_required` | stop that path; report missing credential/role; do not retry; continue DB work |
| HTTP 403 | `permission_denied` | same; record URL and status |
| table/db 404 | `not_found` | check the name via `probe`; correct `--database`/`--table`; log the failed attempt (kept in trace) |
| 5xx / 429 | `http_error` / `rate_limited` | retried up to `--retries` with backoff; final failure recorded |
| timeout | `timeout` | retried; final failure recorded; try a smaller `--size` or raise `--timeout` once |
| connection refused | `connection_refused` | service not started or wrong port; record and continue local DB work |
| cross-origin redirect (301/302/303/307/308 to another scheme/host/port) | `cross_origin_redirect` | refused; never fetch the other origin; report the Location |
| page columns differ from first page | `schema_changes` list | record; `partial` remains false but add an uncertainty; don't silently drop new columns |
| repeated `next_url` | `pagination_loop` failure | stop; report partial fetch |
| invalid JSON | `invalid_json` | record failure, keep previous pages; do not treat as empty success |

`--max-pages` (default 50) is a safety cap; if the table legitimately has more pages, raise
it or slice the fetch by a filter and record both summaries. HTTP trace lines are never
removed — `finalize.py` merges them into `operation_trace.jsonl` and lists failures in
`failure_recovery.json`.

## Filter syntax on Datasette

- exact: `col__exact=value` (also plain `col=value` is accepted by Datasette);
- contains: `col__contains=text`;
- full-text: `q=term` (title/searchable text);
- numeric comparisons: `col__gt=`, `col__gte=`, `col__lt=`, `col__lte=`.
The client passes the `key=value` filter through unchanged (only URL-encoded). A 400
response (`http_error`) usually means a wrong filter column; inspect the 400 body or the
columns in `records.json`/`probe` and correct the filter name.

## HTML / CSV parsing notes

- The client stores raw HTML and tests for `<table`/`<tr`; it does not need BeautifulSoup.
- CSV is parsed only for row counting; if you need row values for decisions, use
  `records.json` (the JSON API) which is normalized and typed, and cross-check the row count
  against CSV.
- Compare HTTP values with SQLite rows by key (e.g. DOI/key) before planning writes:
  differences may be exactly what the migration must fix, or a sign the service is stale —
  record which one and justify your plan.
