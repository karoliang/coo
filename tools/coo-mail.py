#!/usr/bin/env python3
"""Mailbox: plain markdown files under <mailbox_root>/<seat>/inbox/.
  coo-mail.py send --from SEAT --to SEAT --subject S [--type decision|info|rework|stamp] --body-file F
  coo-mail.py list SEAT            unread files, oldest first
  coo-mail.py read SEAT            print every unread message and move it to <seat>/read/
Seat names are validated (no path separators, no leading dot, no '..'). send and read stand down under the kill switch.
Pass long bodies by file, never inline. A message states a decision or an ask; no acknowledgements."""
import argparse, os, re, shutil, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_lib

def box(cfg, seat, sub):
    try: return coo_lib.seat_dir(cfg, seat, sub)
    except ValueError as e: sys.exit(f"coo-mail: {e}")

def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("send"); [s.add_argument(f"--{k}", required=True) for k in ("from", "to", "subject", "body-file")]; s.add_argument("--type", default="info")
    for c in ("list", "read"): sp.add_parser(c).add_argument("seat")
    a = ap.parse_args(); cfg = coo_config.load()
    if a.cmd == "send":
        coo_config.guard(cfg, "coo-mail")
        sender = a.__dict__["from"]
        if not coo_lib.seat_ok(sender): sys.exit("coo-mail: bad --from seat name")
        slug = re.sub(r"[^a-z0-9]+", "-", a.subject.lower()).strip("-")[:40] or "msg"
        d = box(cfg, a.to, "inbox"); os.makedirs(d, exist_ok=True)
        name = f"{time.strftime('%Y%m%dT%H%M%S')}-{sender}-{slug}.md"
        with open(a.__dict__["body_file"]) as bf: body = bf.read()
        hdr = f"from: {sender}\nto: {a.to}\ntype: {re.sub(r'[^a-z]', '', a.type.lower())}\nsubject: {a.subject.splitlines()[0] if a.subject else ''}\n\n"
        coo_lib.atomic_write(os.path.join(d, name), hdr + body, 0o600); print(os.path.join(d, name)); return
    d = box(cfg, a.seat, "inbox"); files = sorted(f for f in os.listdir(d) if f.endswith(".md") and not f.startswith(".")) if os.path.isdir(d) else []
    if a.cmd == "list": print("\n".join(files)); return
    coo_config.guard(cfg, "coo-mail")
    os.makedirs(box(cfg, a.seat, "read"), exist_ok=True)
    for f in files:
        with open(os.path.join(d, f)) as fh: print(f"=== {f}\n" + fh.read())
        shutil.move(os.path.join(d, f), box(cfg, a.seat, "read"))

if __name__ == "__main__": main()
