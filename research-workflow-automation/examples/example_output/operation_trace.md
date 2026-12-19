# Operation trace

Case: `SELF-AUTO-01`

## HTTP requests (18)

| # | step | status | kind | bytes | sha256(12) | url |
|---|---|---|---|---|---|---|
| 1 | http_0001 | 200 | ok | 78 | 9767023fc78a | http://127.0.0.1:52517/ |
| 2 | http_0002 | 200 | ok | 68 | 33f83b0ccb43 | http://127.0.0.1:52517/lib |
| 3 | http_0003 | 200 | ok | 53 | e0b4181c6172 | http://127.0.0.1:52517/-/versions.json |
| 4 | http_0004 | 404 | not_found | 22 | edc3eb965bbb | http://127.0.0.1:52517/lib.json |
| 5 | http_0005 | 200 | ok | 414 | 20a7e00e264d | http://127.0.0.1:52517/lib/items.json?_size=2 |
| 6 | http_0006 | 200 | ok | 400 | e61182e0c98b | http://127.0.0.1:52517/lib/items.json?_size=2&_next=2 |
| 7 | http_0007 | 200 | ok | 253 | 296b07346167 | http://127.0.0.1:52517/lib/items.json?_size=2&_next=4 |
| 8 | http_0008 | 200 | ok | 501 | 5885a34004f2 | http://127.0.0.1:52517/lib/items.csv?_size=max |
| 9 | http_0009 | 200 | ok | 927 | 5be6882797d4 | http://127.0.0.1:52517/lib/items?_size=2 |
| 10 | http_0010 | 200 | ok | 345 | b8f04c993e7d | http://127.0.0.1:52517/lib/items.json?year__exact=2024&_size=2 |
| 11 | http_0011 | 404 | not_found | 28 | 38d48bb248df | http://127.0.0.1:52517/lib/nope.json?_size=50 |
| 12 | http_0012 | 404 | not_found | 28 | 38d48bb248df | http://127.0.0.1:52517/lib/nope.csv?_size=max |
| 13 | http_0013 | 404 | not_found | 28 | 38d48bb248df | http://127.0.0.1:52517/lib/nope?_size=10 |
| 14 | http_0014 | 302 | cross_origin_redirect | 0 |  | http://127.0.0.1:52517/redir |
| 15 | http_0015 | None | timeout | 0 |  | http://127.0.0.1:52517/slow.json |
| 16 | http_0016 | 403 | permission_denied | 22 | 387fe73d9abe | http://127.0.0.1:52517/forbidden.json |
| 17 | http_0017 | 404 | not_found | 22 | edc3eb965bbb | http://127.0.0.1:52517/missing.json |
| 18 | http_0018 | 200 | ok | 16 | 5d2f9a2d1fed | http://127.0.0.1:52517/badjson.json |

## SQLite operations (7)

Mode: atomic | committed: True | dry_run: False | before=eef7bc90a692 after=3521d706c846

| # | op | table | status | detail |
|---|---|---|---|---|
| 0 | insert | items | applied | inserted |
| 1 | insert | items | skipped_duplicate | duplicate by ['key']; left unchanged |
| 2 | update | items | applied | updated 1 row(s) |
| 3 | merge | items | merged | merged drop row into keep row and repointed 1 reference group(s) |
| 4 | delete | items | applied | deleted 1 row(s) |
| 5 | restore | items | restored | row re-inserted from state_before.sqlite |
| 6 | exec | None | applied | exec rows_affected=-1 |
