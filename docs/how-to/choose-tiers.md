# Choose a tier

Tiers say how much checking a change needs. coo computes the tier from the
paths in the pull request diff, not from the ticket. If the ticket claims a
tier, coo uses the higher of the claim and the computed tier.

| Tier | What it covers | What is needed to merge |
| --- | --- | --- |
| A | 1 to 3 files, all docs or tests, no logic | green required checks and a recorded review verdict |
| B | normal code and anything not A or C | green required checks and one independent review of the exact head |
| C | migrations or SQL, auth or access rules, money, legal text, secrets, CI workflows, deploy config, dependency manifests, workflow gate code, configured repo paths | green checks, one independent review, a recorded security verdict, and the CTO's review and merge (the CTO stamp; a seat cannot merge tier C) |

An author never reviews their own work. Tests and docs still need a recorded
verdict from another reviewer, even for tier A. Tier C is refused when no
security lane is configured.

## How to choose

- If your change is only docs or tests, keep it to three files or fewer.
- If you change any code, expect tier B.
- If you change a login, a payment, a secret, a workflow, a migration, or a
  dependency file, expect tier C. Do not try to avoid tier C by editing the
  file from another path.
- If you are unsure, choose the higher tier.

This command prints the tier and the reasons for a path:

```bash
python3 tools/tier.py README.md
```

`README.md` is tier A. The full rules are in
[review tiers](../review-tiers.md). A ticket may carry
both a safe first slice and a later gated part; list the later part under
`split` in the ticket instead of mixing it into the same change.
