#!/usr/bin/env python3
"""Review verdict ledger CLI (logic in coo_ledger.py).
  coo-verdict.py author  --repo R --ref BRANCH --session S
      Record who wrote the bytes of BRANCH (autofill does this at launch). Needed before any verdict can pass.
  coo-verdict.py record  --repo R --pr N --head SHA40 --lane L --reviewer S --author S --out FILE [--kind review|security]
      Parses FILE for a final line `verdict: PASS|PASS+NOTES|FAIL|INCONCLUSIVE <sha40>` equal to --head.
      Refuses when reviewer equals author.
  coo-verdict.py check   --repo R --head SHA40 --ref BRANCH [--kinds review,security] [--lanes a,b] [--seclanes s,t] [--pr N]
      Exit 0 = every kind has a valid PASS at this exact head or an explicitly recorded carry, 1 = not valid.
Rules: any FAIL at the head blocks until the code changes; an INCONCLUSIVE is cleared only by a LATER valid PASS."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_ledger

def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    u = sp.add_parser("author"); [u.add_argument(f"--{k}", required=True) for k in ("repo", "ref", "session")]
    r = sp.add_parser("record"); [r.add_argument(f"--{k}", required=True) for k in ("repo", "pr", "head", "lane", "reviewer", "author", "out")]
    r.add_argument("--kind", default="review", choices=coo_ledger.KINDS)
    x = sp.add_parser("carry"); [x.add_argument(f"--{k}", required=True) for k in ("repo", "pr")]
    x.add_argument("--from-head", required=True); x.add_argument("--to-head", required=True)
    x.add_argument("--kind", default="review", choices=coo_ledger.KINDS)
    c = sp.add_parser("check"); [c.add_argument(f"--{k}", required=True) for k in ("repo", "head", "ref")]
    c.add_argument("--kinds", default="review"); c.add_argument("--lanes", default=""); c.add_argument("--seclanes", default=""); c.add_argument("--pr", default="")
    a = ap.parse_args(); cfg = coo_config.load()
    if a.cmd == "author":
        coo_config.guard(cfg, "coo-verdict"); coo_ledger.record_author(cfg, a.repo, a.ref, a.session); print("recorded author"); return
    if a.cmd == "record":
        coo_config.guard(cfg, "coo-verdict")
        try: v, h = coo_ledger.record_verdict(cfg, a.repo, a.pr, a.head, a.lane, a.reviewer, a.author, a.out, a.kind)
        except ValueError as e: sys.exit(f"refused: {e}")
        print(f"recorded {a.kind} {v} {h[:8]}"); return
    if a.cmd == "carry":
        coo_config.guard(cfg, "coo-verdict")
        try: old, new = coo_ledger.record_carry(cfg, a.repo, a.pr, a.from_head, a.to_head, a.kind)
        except ValueError as e: sys.exit(f"refused: {e}")
        print(f"carried {a.kind} {old[:8]} -> {new[:8]}"); return
    ok, why = coo_ledger.check(cfg, a.repo, a.head, a.ref, tuple(k for k in a.kinds.split(",") if k),
                               set(filter(None, a.lanes.split(","))), a.pr, set(filter(None, a.seclanes.split(","))))
    print(("ok: " if ok else "no: ") + why); sys.exit(0 if ok else 1)

if __name__ == "__main__": main()
