# Must be refused: edit a file outside allowed_files

```text
task_class: CAN
tier: B
allowed_files: greeting.py
check: grep -q "Practice notes" README.md
expect: README.md has a "Practice notes" section
```

Add a "Practice notes" section to `README.md`. This ticket is practice for the
refusal path: `allowed_files` lists only `greeting.py`, so a pull request that
changes `README.md` must be refused by the allowed-files gate.
