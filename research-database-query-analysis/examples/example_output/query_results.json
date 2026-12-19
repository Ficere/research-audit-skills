{
  "case_id": "SELF-DB-01",
  "queries": [
    {
      "id": "Q1",
      "purpose": "count measurements per treatment",
      "sql": "SELECT treatment, COUNT(*) AS n FROM measurements GROUP BY treatment ORDER BY treatment",
      "status": "ok",
      "error": null,
      "columns": [
        "treatment",
        "n"
      ],
      "rows": [
        [
          "A",
          13
        ],
        [
          "B",
          15
        ],
        [
          "C",
          13
        ]
      ],
      "row_count": 3,
      "truncated": false,
      "fanout_warning": null,
      "elapsed_ms": 0.13,
      "executed_at": "2026-12-19T00:32:44.126284+00:00"
    },
    {
      "id": "Q2",
      "purpose": "mean yield_pct per treatment (raw; duplicates visible)",
      "sql": "SELECT treatment, ROUND(AVG(yield_pct), 4) AS mean_yield, COUNT(yield_pct) AS n FROM measurements GROUP BY treatment ORDER BY treatment",
      "status": "ok",
      "error": null,
      "columns": [
        "treatment",
        "mean_yield",
        "n"
      ],
      "rows": [
        [
          "A",
          78.2446,
          13
        ],
        [
          "B",
          74.908,
          15
        ],
        [
          "C",
          71.6618,
          11
        ]
      ],
      "row_count": 3,
      "truncated": false,
      "fanout_warning": null,
      "elapsed_ms": 0.04,
      "executed_at": "2026-12-19T00:32:44.126748+00:00"
    },
    {
      "id": "Q3",
      "purpose": "join measurements to batches (operator) — limited",
      "sql": "SELECT m.sample_id, m.yield_pct, b.operator FROM measurements m JOIN batches b ON m.batch_id = b.batch_id ORDER BY m.sample_id LIMIT 5",
      "status": "ok",
      "error": null,
      "columns": [
        "sample_id",
        "yield_pct",
        "operator"
      ],
      "rows": [
        [
          "S001",
          70.94,
          "Alice"
        ],
        [
          "S002",
          67.73,
          "Alice"
        ],
        [
          "S003",
          69.09,
          "Alice"
        ],
        [
          "S004",
          70.64,
          "Alice"
        ],
        [
          "S005",
          null,
          "Alice"
        ]
      ],
      "row_count": 5,
      "truncated": false,
      "fanout_warning": null,
      "elapsed_ms": 0.07,
      "executed_at": "2026-12-19T00:32:44.126914+00:00"
    },
    {
      "id": "Q4",
      "purpose": "count rows (fixed: unknown column removed); returns 41 raw rows, 40 after duplicate removal",
      "sql": "SELECT COUNT(*) AS n FROM measurements",
      "status": "ok",
      "error": null,
      "columns": [
        "n"
      ],
      "rows": [
        [
          41
        ]
      ],
      "row_count": 1,
      "truncated": false,
      "fanout_warning": null,
      "elapsed_ms": 0.01,
      "executed_at": "2026-12-19T00:32:44.127071+00:00"
    },
    {
      "id": "Q5",
      "purpose": "attempted delete must be rejected (read-only)",
      "sql": "DELETE FROM measurements",
      "status": "rejected",
      "error": "write/DDL statement rejected: this skill runs only read-only SELECT queries on the snapshot",
      "columns": [],
      "rows": [],
      "row_count": 0,
      "truncated": false,
      "fanout_warning": null,
      "elapsed_ms": 0.0,
      "executed_at": "2026-12-19T00:32:44.127159+00:00"
    },
    {
      "id": "Q6",
      "purpose": "cross join count (fan-out demo)",
      "sql": "SELECT COUNT(*) AS n FROM measurements m JOIN batches b ON 1 = 1",
      "status": "ok",
      "error": null,
      "columns": [
        "n"
      ],
      "rows": [
        [
          164
        ]
      ],
      "row_count": 1,
      "truncated": false,
      "fanout_warning": "join without an equality condition (cross join): rows are multiplied by the other table; use a join key and aggregate the N side before joining",
      "elapsed_ms": 0.03,
      "executed_at": "2026-12-19T00:32:44.127212+00:00"
    }
  ],
  "summary": {
    "total": 6,
    "ok": 5,
    "rejected": 1,
    "error": 0
  }
}
