#!/usr/bin/env python3
"""coo-clean.py [--apply] [--ctx FILE.json] {scratch|logs|mailbox|disk|all}
Runtime tidy under state_dir and the mailbox. Dry run unless --apply; stands down under the kill switch when applying.
  scratch  stale worker prompt and output files (<state>/<repo>/work, older than tidy.work_days, default 14), stale dirs under
           <state>/runs and <state>/tmp (no file changed for tidy.tmp_hours, default 24), leftover *.tmp files (over 1 hour),
           stale *.lock files whose pid is dead. Anything a live worker title mentions is skipped, anything changed in the last
           hour is skipped, symlinks are never followed, and the verdict ledger, decision log, mailbox, kill switch and logs
           are never touched. Safe to run while loops and workers are running.
  logs     copy-truncate any <state>/logs/*.log over tidy.log_max_mb (default 5): the cut part is gzipped to logs/archive/,
           the last 1 MB stays in place; keeps tidy.log_archives (default 14) archives per log.
  mailbox  moves read notes older than tidy.mailbox_archive_hours (default 720) to <seat>/archive/<YYYY-MM>/. Never deletes.
  disk     compares free space under state_dir with tidy.disk_soft_gb (10) and tidy.disk_hard_gb (3); exit 0 ok, 3 soft, 4 hard.
           With --apply it leaves one note for the tidy.cto_seat inbox. A soft alarm halves the scratch retention in `all`."""
import argparse, glob, gzip, json, os, re, shutil, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_ledger, coo_lib

def newest(path):
    """Newest mtime in a file or tree; None if the tree holds a symlink (never follow, never delete)."""
    if os.path.islink(path): return None
    if not os.path.isdir(path): return os.path.getmtime(path)
    t = os.path.getmtime(path)
    for d, dirs, files in os.walk(path):
        for n in dirs + files:
            p = os.path.join(d, n)
            if os.path.islink(p): return None
            try: t = max(t, os.path.getmtime(p))
            except OSError: pass
    return t

def tag_live(titles, name):
    return any(re.match(rf"^{re.escape(w)}(?!\d)", name) for t in titles for w in t.split()[2:3])

def pid_dead(path):
    try: pid = int(open(path).read().split()[0])
    except (OSError, ValueError, IndexError): return False
    try: os.kill(pid, 0)
    except ProcessLookupError: return True
    except PermissionError: return False
    return False

def protected(cfg):
    """Ledger, decision log, mailbox, kill switch, and every review output a ledger row points at (verdicts re-read them)."""
    s = cfg["site"]
    p = {os.path.realpath(s[k]) for k in ("verdicts_file", "decisions_log", "mailbox_root", "kill_switch")}
    return p | {os.path.realpath(x["out"]) for x in coo_ledger.rows(cfg) if x.get("out")}

def scratch(cfg, titles, apply, log, shrink=1.0, now=None):
    now = now or time.time(); state = os.path.realpath(cfg["site"]["state_dir"]); prot = protected(cfg)
    work_s = coo_config.opt(cfg, "tidy.work_days", 14) * 86400 * shrink; tmp_s = coo_config.opt(cfg, "tidy.tmp_hours", 24) * 3600 * shrink
    cap = coo_config.opt(cfg, "tidy.max_deletions_per_run", 500); n = 0
    if titles is None: log("worker list unavailable: skipping scratch cleanup (liveness unknown)"); return 0
    def drop(path, why):
        nonlocal n
        rp = os.path.realpath(path)
        if n >= cap or os.path.commonpath([state, rp]) != state or rp == state or rp in prot or os.path.islink(path): return
        if any(rp == q or rp.startswith(q + os.sep) for q in prot): return
        if os.path.relpath(rp, state).split(os.sep)[0] == "logs": return
        n += 1; log(f"delete {os.path.relpath(rp, state)} ({why})")
        if apply:
            nw = newest(path)                                  # re-check right before deleting
            if nw is None or time.time() - nw < 3600: log("  changed again, kept"); return
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    if not os.path.isdir(state): return 0
    for d, dirs, files in os.walk(state):                      # leftovers of atomic writes and stale locks
        if d[len(state):].count(os.sep) > 3: dirs[:] = []
        dirs[:] = [x for x in dirs if x != "logs" and not os.path.islink(os.path.join(d, x))]
        for f in files:
            p = os.path.join(d, f)
            if os.path.islink(p): continue
            age = now - os.path.getmtime(p)
            if f.endswith(".tmp") and age > 3600: drop(p, "stale temp file")
            elif f.endswith(".lock") and age > 6 * 3600 and pid_dead(p): drop(p, "stale lock, owner dead")
    for p in glob.glob(os.path.join(state, "*", "work", "*")):
        nw = newest(p)
        if nw is not None and now - nw > work_s and not tag_live(titles, os.path.basename(p)): drop(p, "old worker file")
    for p in glob.glob(os.path.join(state, "runs", "*")) + glob.glob(os.path.join(state, "tmp", "*")):
        nw = newest(p)
        if nw is not None and now - nw > tmp_s and not tag_live(titles, os.path.basename(p)): drop(p, "stale run or temp dir")
    return n

def logs(cfg, apply, log):
    ld = os.path.join(cfg["site"]["state_dir"], "logs"); mx = coo_config.opt(cfg, "tidy.log_max_mb", 5) * 1048576
    keep = coo_config.opt(cfg, "tidy.log_archives", 14); n = 0
    for p in sorted(glob.glob(os.path.join(ld, "*.log"))):
        if os.path.islink(p) or os.path.getsize(p) <= mx: continue
        n += 1; log(f"rotate {os.path.basename(p)} ({os.path.getsize(p) // 1048576} MB)")
        if not apply: continue
        with open(p, "r+b") as f:
            data = f.read(); cut = data[-1048576:]; cut = cut[cut.find(b"\n") + 1:] if len(data) > 1048576 else data
            head = data[:len(data) - len(cut)]
            os.makedirs(os.path.join(ld, "archive"), exist_ok=True)
            base = os.path.join(ld, "archive", f"{os.path.basename(p)[:-4]}-{time.strftime('%Y%m%dT%H%M%S')}.gz")
            with gzip.open(base, "wb") as g: g.write(head)
            f.seek(0); f.write(cut); f.truncate()              # same inode, so append-mode writers keep working
        arcs = sorted(glob.glob(os.path.join(ld, "archive", os.path.basename(p)[:-4] + "-*.gz")))
        for old in arcs[:-keep]: os.remove(old); log(f"delete archive {os.path.basename(old)}")
    return n

def mailbox(cfg, apply, log, now=None):
    now = now or time.time(); root = cfg["site"]["mailbox_root"]; age = coo_config.opt(cfg, "tidy.mailbox_archive_hours", 720) * 3600; n = 0
    if not os.path.isdir(root): return 0
    for seat in sorted(os.listdir(root)):
        if not coo_lib.seat_ok(seat) or os.path.islink(os.path.join(root, seat)): continue
        rd = coo_lib.seat_dir(cfg, seat, "read")
        for f in sorted(glob.glob(os.path.join(rd, "*.md"))):
            if os.path.islink(f) or now - os.path.getmtime(f) < age: continue
            month = time.strftime("%Y-%m", time.localtime(os.path.getmtime(f))); n += 1; log(f"archive {seat}/{os.path.basename(f)} -> archive/{month}")
            if apply:
                dst = os.path.join(coo_lib.seat_dir(cfg, seat, "archive"), month); os.makedirs(dst, exist_ok=True); shutil.move(f, dst)
    return n

def disk(cfg, apply, log):
    p = cfg["site"]["state_dir"]
    while not os.path.exists(p) and os.path.dirname(p) != p: p = os.path.dirname(p)
    free = shutil.disk_usage(p).free / 2**30
    hard, soft = coo_config.opt(cfg, "tidy.disk_hard_gb", 3), coo_config.opt(cfg, "tidy.disk_soft_gb", 10)
    lvl = 2 if free < hard else 1 if free < soft else 0
    log(f"disk free {free:.1f} GB (soft {soft}, hard {hard}): {['ok', 'SOFT alarm', 'HARD alarm'][lvl]}")
    if lvl and apply:
        coo_lib.note(cfg, coo_config.opt(cfg, "tidy.cto_seat", "cto"), "disk-alarm.md", f"Disk alarm: {free:.1f} GB free under the coo state dir (soft {soft} GB, hard {hard} GB). Run coo-clean.py and coo-reap.py, then free space by hand.\n")
    return lvl

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--apply", action="store_true"); ap.add_argument("--ctx")
    ap.add_argument("what", choices=["scratch", "logs", "mailbox", "disk", "all"]); a = ap.parse_args(); cfg = coo_config.load()
    coo_config.guard(cfg, "coo-clean", not a.apply)
    if a.apply:
        why = coo_lib.state_unsafe(cfg) or (None if os.path.isfile(os.path.join(cfg["site"]["state_dir"], coo_lib.MARKER)) else f"no {coo_lib.MARKER} marker in state_dir")
        if why: sys.exit(f"coo-clean: refusing to apply: {why}")
    log = coo_lib.logger(cfg, "tidy", not a.apply); rc = 0
    lvl = disk(cfg, a.apply, log) if a.what in ("disk", "all") else 0
    if a.what in ("scratch", "all"):
        titles = json.load(open(a.ctx)).get("live") if a.ctx else coo_lib.live_workers(cfg)
        scratch(cfg, titles, a.apply, log, 0.5 if lvl else 1.0)
    if a.what in ("logs", "all"): logs(cfg, a.apply, log)
    if a.what in ("mailbox", "all"): mailbox(cfg, a.apply, log)
    sys.exit(3 if lvl == 1 and a.what == "disk" else 4 if lvl == 2 and a.what == "disk" else rc)

if __name__ == "__main__": main()
