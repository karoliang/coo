# Local live smoke

Run the offline smoke harness with:

```sh
python3 tests/smoke/smoke.py
```

The harness creates a temporary bare Git remote, product clone, config, state directory, and `gh` stand-in. It exercises the live loops without a GitHub connection and removes its temporary directory when it exits. `fake_gh.py` accepts `COO_FAKE_GH_FAILURE=404`, `502`, `empty`, or `rotate` for safe-stop checks.

Run `bash tools/coo-check.sh` for the unit suite and repository gate. The local gate runs this harness too: its `smoke` step runs `python3 tests/smoke/smoke.py` through the same `step` helper as every other check, so all six smoke checks must pass for the gate to print `coo-check: all good`, and a failure prints the full smoke output. The smoke step needs no network, no `gh`, and no packages beyond the Python standard library and `git`.
