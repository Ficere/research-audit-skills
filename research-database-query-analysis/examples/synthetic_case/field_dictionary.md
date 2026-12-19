# 数据库快照与字段画像 — SELF-DB-01

## 表与来源

- `batches` ← lab.sqlite:batches (sqlite, rows=4, sha256=008ec3776b15ae04…)
- `measurements` ← lab.sqlite:measurements (sqlite, rows=41, sha256=008ec3776b15ae04…)
- `sites` ← sites.csv:sites (csv, rows=2, sha256=5b56f9ed4ba954fb…)

## 表概览

### batches  (rows=4, columns=5, full-row duplicate groups=0)

| column | type | missing | distinct | min | max | unique? | top values |
|---|---|---|---|---|---|---|---|
| batch_id | text | 0 (0.0%) | 4 | — | — | yes | B1×1; B2×1; B3×1 |
| operator | text | 0 (0.0%) | 4 | — | — | yes | Alice×1; Bob×1; Carol×1 |
| reactor | text | 0 (0.0%) | 2 | — | — |  | R1×2; R2×2 |
| site | text | 0 (0.0%) | 2 | — | — |  | North×2; South×2 |
| started_on | text | 0 (0.0%) | 4 | — | — | yes | 2027-01-05×1; 2027-01-12×1; 2027-01-19×1 |

- sample: ["B1", "Alice", "R1", "North", "2027-01-05"]

### measurements  (rows=41, columns=7, full-row duplicate groups=1)

| column | type | missing | distinct | min | max | unique? | top values |
|---|---|---|---|---|---|---|---|
| sample_id | text | 0 (0.0%) | 40 | — | — |  | S010×2; S001×1; S002×1 |
| batch_id | text | 0 (0.0%) | 4 | — | — |  | B1×11; B2×10; B3×10 |
| treatment | text | 0 (0.0%) | 3 | — | — |  | B×15; A×13; C×13 |
| temp_C | num | 1 (2.439%) | 39 | 20.25 | 30.0 |  | 22.5×2; 20.25×1; 20.5×1 |
| yield_pct | num | 2 (4.878%) | 37 | 65.94 | 150.0 |  | 73.19×2; 76.29×2; 65.94×1 |
| impurity_pct | num | 0 (0.0%) | 7 | 0.8 | 1.7 |  | 1.25×7; 0.95×6; 1.1×6 |
| measured_at | text | 0 (0.0%) | 28 | — | — |  | 2027-02-11×3; 2027-02-02×2; 2027-02-03×2 |

- sample: ["S001", "B1", "B", 20.25, 70.94, 0.95, "2027-02-02"]

### sites  (rows=2, columns=3, full-row duplicate groups=0)

| column | type | missing | distinct | min | max | unique? | top values |
|---|---|---|---|---|---|---|---|
| site | text | 0 (0.0%) | 2 | — | — | yes | North×1; South×1 |
| country | text | 0 (0.0%) | 1 | — | — |  | China×2 |
| region | text | 0 (0.0%) | 1 | — | — |  | East Asia×2 |

- sample: ["North", "China", "East Asia"]

## 连接候选（join candidates）

| left | right | reason | overlap | coverage(L/R) | cardinality | fan-out risk | hint |
|---|---|---|---|---|---|---|---|
| measurements.batch_id | batches.batch_id | declared foreign key | 4 | 1.0/1.0 | N:1 | no | ok |
| batches.batch_id | measurements.batch_id | same column name | 4 | 1.0/1.0 | 1:N | yes | aggregate the N side first |
| batches.site | sites.site | same column name | 2 | 1.0/1.0 | N:1 | no | ok |

字典覆盖：12/15 列有说明
