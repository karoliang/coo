# Apply guard for reviewed migrations

Rule: **the approved count query is the query the apply runs.**

A reviewer approves a migration after seeing a count ("this touches 42 rows"). If the apply later uses a slightly different predicate, the approval no longer covers what runs. The guard removes that gap by construction.

`tools/coo-apply-guard.py` builds one apply file. It only writes files; it never connects to a database.

```
coo-apply-guard.py --migration m.sql --version 20261220120000 --name add_thing \
    --count-sql approved-count.sql --expected approved-expected.txt --out apply.sql [--probe-out probe.sql]
```

The generated file is one transaction:

1. `BEGIN`.
2. The approved count SQL, wrapped so each row becomes one text line (columns joined with `|`, NULL as empty, lines sorted). If the result differs from the approved expected output the file runs `RAISE EXCEPTION` and nothing else happens.
3. The migration bytes, with their own `BEGIN` and `COMMIT` lines removed (plpgsql `BEGIN`/`END` inside function bodies are kept).
4. The migration ledger insert (`--ledger-table`, default `supabase_migrations.schema_migrations`, columns `version` and `name`).
5. `COMMIT`.

## Steps

1. Write the count as a single read-only `SELECT` or `WITH` statement in a file.
2. Run `--probe-out probe.sql` and run that probe read-only against the target. Its output is the exact text the guard compares.
3. The approver reads the output and saves it as the expected file. That file is the approval record.
4. Build the apply file and apply it through your normal, owner-gated path.

## Refusals

The tool refuses to build when no count SQL is given, unless `--no-count --reason "why"` is passed (the reason is written into the file header, for example "new empty table"). It also refuses a count with more than one statement or a write keyword, a dollar quote in the count or expected text, a migration containing `ROLLBACK`, and a bad version or name.

Never edit a generated apply file by hand: rebuild it.
