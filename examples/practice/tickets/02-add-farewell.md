# Add a farewell function

```text
task_class: CAN
tier: B
allowed_files: greeting.py, test_greeting.py
check: python3 -c "from greeting import farewell; assert farewell('Ada') == 'Goodbye, Ada!'"
expect: greeting.farewell("Ada") returns "Goodbye, Ada!" and a test covers it
```

Add `farewell(name)` to `greeting.py`. It returns `Goodbye, <name>!`. Add a
test for it in `test_greeting.py`.
