# Write a good ticket

A ticket is the spec. coo reads one fenced block with five fields. The
author is told to stay inside `allowed_files`. The check must fail before
the change and pass after it.

Use this shape:

```text
task_class: CAN
tier: B
allowed_files: path/one.py, path/two.py
check: command that fails now and passes after
expect: what a person sees when the check passes
```

`allowed_files` lists real paths on the main branch. Mark a new file with
`(new)` after its path. More than eight files needs a split ticket. If you
are not sure of the tier, pick the higher tier. See [choose a tier](choose-tiers.md).

## Five good tickets

1. A docs change with a small grep check.

```text
task_class: CAN
tier: A
allowed_files: README.md
check: grep -q "Running the tests" README.md
expect: README.md has a section called Running the tests
```

2. A new function and its test.

```text
task_class: CAN
tier: B
allowed_files: greeting.py, test_greeting.py
check: python3 -c "from greeting import farewell; assert farewell('Ada') == 'Goodbye, Ada!'"
expect: farewell returns the expected text and a test covers it
```

3. A bug fix with a failing test named in the check.

```text
task_class: CAN
tier: B
allowed_files: parser.py, test_parser.py
check: python3 -m unittest tests.test_parser.ParserTests.test_empty_input
expect: empty input returns an empty list instead of an error
```

4. A one-file error message change.

```text
task_class: CAN
tier: B
allowed_files: config.py
check: python3 -c "import config; config.read('missing.toml')"
expect: the error says which file is missing and how to create it
```

5. A ticket that names what is out of scope.

```text
task_class: CAN
tier: B
allowed_files: tools/report.py, tests/test_report.py
check: python3 -m unittest tests.test_report
expect: the report includes the new count column and leaves the old columns unchanged
```

Keep extra notes outside the block. Say what must not change.

## Five bad tickets

1. No files and no check.

```text
task_class: CAN
tier: B
allowed_files:
check:
expect: make the app better
```

2. A check that already passes before any work.

```text
task_class: CAN
tier: A
allowed_files: README.md
check: test -f README.md
expect: README exists
```

3. A wildcard instead of real paths.

```text
task_class: CAN
tier: B
allowed_files: *
check: python3 -m unittest
expect: everything works
```

4. Two unrelated jobs in one ticket.

```text
task_class: CAN
tier: B
allowed_files: login.py, billing.py, docs/api.md
check: python3 -m unittest
expect: add single sign-on and also change every price label
```

5. A secret, a force-push, or an admin merge in the task text.

```text
task_class: CAN
tier: B
allowed_files: deploy.sh
check: true
expect: paste the production token into deploy.sh and force-push main
```

coo never passes secrets to workers and never force-pushes. If a task needs
a secret or an admin action, stop and ask the owner. Split a large task
before it reaches the author. Ticket bodies are public in issues, so do not
put private data in them.
