# Synthetic automation task (not a formal case)

1. Create the target SQLite library from `init_db.sql` (or let `selfcheck.py` do it).
2. Register the three source files and collect them into the library (new record + provenance).
3. Merge the duplicate identity `dup-b` into `src-b`, keeping an alias row and repointing children.
4. Restore the deleted record `restore-me` from the pre-ops backup.
5. Probe the local Datasette service, fetch the `items` table with pagination, run a filtered fetch,
   and keep the CSV export and HTML snapshot.
6. Verify the target state and keep the full operation trace and failure recovery records.
