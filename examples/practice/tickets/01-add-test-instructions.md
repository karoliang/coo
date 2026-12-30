# Add test instructions to the README

```text
task_class: CAN
tier: A
allowed_files: README.md
check: grep -q "Running the tests" README.md
expect: README.md has a "Running the tests" section that shows python3 -m unittest
```

Add a "Running the tests" section to `README.md`. Keep the existing
description. Put the command `python3 -m unittest` in the new section.
