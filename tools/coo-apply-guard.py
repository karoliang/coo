#!/usr/bin/env python3
"""coo-apply-guard.py: build the apply file for one reviewed migration.
The approved count query is the query the apply runs. This tool ONLY writes files; it never connects to a database.

  coo-apply-guard.py --migration M.sql --version 20261220120000 --name add_thing \\
      --count-sql approved-count.sql --expected approved-expected.txt --out apply.sql [--probe-out probe.sql]
  coo-apply-guard.py ... --no-count --reason "new empty table, nothing to count" --out apply.sql

The count SQL must be one SELECT or WITH statement. It is wrapped so each row becomes one text line (columns joined
with '|', NULL as empty) and the lines are sorted. The expected file holds those lines (blank lines ignored, order
ignored). Use --probe-out to get the read-only probe that prints exactly this normalised text, run it on production
read-only, and approve its output as the expected file. The apply transaction is: BEGIN; guard (RAISE EXCEPTION on
mismatch); migration bytes with BEGIN/COMMIT removed; schema_migrations insert; COMMIT.
Options: --ledger-table (default supabase_migrations.schema_migrations, columns version and name; change it to your migration tool's table)."""
import argparse, re, sys

TAG = "$coo_do$"   # outer DO quote
ETAG = "$coo_exp$"  # inner quote for the approved text
STMT_END = re.compile(r"^\s*(BEGIN|START\s+TRANSACTION|COMMIT)\s*(TRANSACTION|WORK)?\s*;\s*(--.*)?$", re.I)  # END; is left alone: it closes plpgsql blocks

def die(msg):
    sys.exit(f"coo-apply-guard: refused: {msg}")

def without_sql_comments_and_strings(sql):
    """Replace SQL comments and quoted text with spaces, preserving offsets/newlines."""
    out = list(sql)
    i = 0
    n = len(sql)
    while i < n:
        start = i
        if sql.startswith("--", i):
            end = sql.find("\n", i)
            i = n if end < 0 else end
        elif sql.startswith("/*", i):
            i += 2
            depth = 1
            while i < n and depth:
                if sql.startswith("/*", i):
                    depth += 1
                    i += 2
                elif sql.startswith("*/", i):
                    depth -= 1
                    i += 2
                else:
                    i += 1
        elif sql[i] == "'":
            escape_string = i > 0 and sql[i - 1] in "Ee" and (i < 2 or not (sql[i - 2].isalnum() or sql[i - 2] in "_$"))
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                    else:
                        i += 1
                        break
                elif escape_string and sql[i] == "\\" and i + 1 < n:
                    i += 2
                else:
                    i += 1
        elif sql[i] == '"':
            i += 1
            while i < n:
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    i += 1
        elif sql[i] == "$":
            match = re.match(r"\$[A-Za-z_0-9]*\$", sql[i:])
            if match:
                tag = match.group(0)
                end = sql.find(tag, i + len(tag))
                i = n if end < 0 else end + len(tag)
            else:
                i += 1
        else:
            i += 1
            continue
        for j in range(start, i):
            if out[j] != "\n":
                out[j] = " "
    return "".join(out)

def strip_tx(sql):
    """Remove standalone BEGIN/COMMIT lines. Refuses ROLLBACK and COMMIT/BEGIN written mid-line with other statements."""
    visible = without_sql_comments_and_strings(sql)
    if re.search(r"\bROLLBACK\b", visible, re.I):
        die("migration contains ROLLBACK")
    if re.search(r"(?im)^\s*BEGIN\s+ISOLATION\s+LEVEL\b[^;\n]*;", visible):
        die("migration cannot be embedded because it opens its own transaction with BEGIN ISOLATION LEVEL")
    out = []
    for line in sql.splitlines():
        if STMT_END.match(line): continue
        out.append(line)
    body = "\n".join(out).strip("\n") + "\n"
    if re.search(r"(?im)^(?!\s*--).*\bCOMMIT\s*;", body): die("COMMIT found inside a line with other text; put it on its own line")
    return body

def clean_count(sql):
    s = re.sub(r"(?m)^\s*--.*$", "", sql).strip()
    s = s.rstrip(";").strip() if s.endswith(";") else s
    if not s: die("count SQL is empty")
    if ";" in s: die("count SQL must be a single statement (found an inner semicolon)")
    if not re.match(r"(?is)^(select|with)\b", s): die("count SQL must start with SELECT or WITH")
    if re.search(r"(?i)\b(insert|update|delete|drop|alter|truncate|create|grant)\b", s):
        die("count SQL may only read (found a write keyword)")
    if re.search(r"\$[A-Za-z_0-9]*\$", s): die("count SQL contains a dollar quote")
    return s

def wrapped(count_sql):
    """One query that returns the normalised text: sorted lines, columns joined with '|'."""
    return ("SELECT coalesce(string_agg(l, E'\\n' ORDER BY l), '') FROM (\n"
            "  SELECT (SELECT string_agg(coalesce(v, ''), '|') FROM json_each_text(row_to_json(r)) AS j(k, v)) AS l\n"
            f"  FROM (\n{count_sql}\n  ) r\n) lines")

def norm_expected(text):
    lines = sorted(l.rstrip() for l in text.splitlines() if l.strip())
    s = "\n".join(lines)
    if "$" in s: die("expected output must not contain a dollar sign")
    return s

def build(migration_sql, version, name, count_sql=None, expected=None, no_count_reason=None, ledger="supabase_migrations.schema_migrations"):
    if not re.fullmatch(r"\d{8,20}", version): die("version must be digits only")
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", name): die("name must be letters, digits, _ or -")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*", ledger): die("bad ledger table name")
    mig = strip_tx(migration_sql)
    if not mig.strip(): die("migration is empty after stripping BEGIN/COMMIT")
    head = [f"-- apply file for migration {version}_{name}; generated by coo-apply-guard.py, do not edit by hand, rebuild it",
            "-- The approved count query is the query this apply runs."]
    if count_sql is None:
        if not no_count_reason or not no_count_reason.strip(): die("no count SQL given; pass --count-sql and --expected, or --no-count with --reason")
        reason = re.sub(r"[\r\n]+", " ", no_count_reason.strip())
        head.append(f"-- NO COUNT GUARD: {reason}")
        guard = ""
    else:
        if expected is None: die("--count-sql needs --expected (the approved output)")
        q = wrapped(clean_count(count_sql)); exp = norm_expected(expected)
        guard = (f"DO {TAG}\nDECLARE actual text; approved text := {ETAG}{exp}{ETAG};\nBEGIN\n"
                 f"  actual := ({q});\n"
                 "  IF actual IS DISTINCT FROM approved THEN\n"
                 "    RAISE EXCEPTION 'coo-apply-guard: count differs from the approved output; expected [%] got [%]', approved, actual;\n"
                 "  END IF;\nEND\n" + TAG + ";\n")
    ins = f"INSERT INTO {ledger} (version, name) VALUES ('{version}', '{name}');\n"
    return "\n".join(head) + "\nBEGIN;\n" + guard + "-- migration bytes (BEGIN/COMMIT removed)\n" + mig + "-- schema_migrations ledger\n" + ins + "COMMIT;\n"

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--migration", required=True); ap.add_argument("--version", required=True); ap.add_argument("--name", required=True)
    ap.add_argument("--count-sql"); ap.add_argument("--expected"); ap.add_argument("--out", required=True)
    ap.add_argument("--probe-out"); ap.add_argument("--no-count", action="store_true"); ap.add_argument("--reason")
    ap.add_argument("--ledger-table", default="supabase_migrations.schema_migrations")
    a = ap.parse_args()
    rd = lambda p: open(p).read()
    if a.no_count and a.count_sql: die("give --count-sql or --no-count, not both")
    if not a.no_count and not a.count_sql: die("no count SQL given; pass --count-sql and --expected, or --no-count with --reason")
    out = build(rd(a.migration), a.version, a.name, rd(a.count_sql) if a.count_sql else None,
                rd(a.expected) if a.expected else None, a.reason if a.no_count else None, a.ledger_table)
    if a.probe_out:
        if not a.count_sql: die("--probe-out needs --count-sql")
        open(a.probe_out, "w").write("-- read-only probe: prints the normalised text the apply guard compares\n" + wrapped(clean_count(rd(a.count_sql))) + ";\n")
    open(a.out, "w").write(out)
    print(f"wrote {a.out} ({'count guard' if a.count_sql else 'NO count guard: ' + a.reason})")

if __name__ == "__main__":
    main()
