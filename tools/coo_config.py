#!/usr/bin/env python3
"""Config loader shared by every coo tool. Python 3.11+ (tomllib)."""
import sys
if sys.version_info < (3, 11):
    sys.exit(f"coo needs Python 3.11 or newer; found {sys.version_info[0]}.{sys.version_info[1]}")
import os, re, tomllib

CANDIDATES = ("COO_CONFIG", "./coo.toml", "~/.config/coo/coo.toml")

def _expand(v):
    if isinstance(v, str):
        def expand_var(match):
            token = match.group(0)
            name = match.group(1) or match.group(2)
            if name.startswith("COO_"):
                return token
            return os.environ.get(name, token)

        expanded = re.sub(r"\$([A-Za-z_][A-Za-z0-9_]*)|\$\{([^}]+)\}", expand_var, v)
        return os.path.expanduser(expanded)
    if isinstance(v, dict):
        return {k: _expand(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_expand(x) for x in v]
    return v

def find():
    env = os.environ.get("COO_CONFIG")
    if env:
        return os.path.expanduser(env)
    for c in CANDIDATES[1:]:
        p = os.path.expanduser(c)
        if os.path.exists(p):
            return p
    return None

def load(path=None):
    path = path or find()
    if not path or not os.path.exists(path):
        sys.exit("coo: no config found. Copy coo.example.toml to coo.toml or set COO_CONFIG.")
    with open(path, "rb") as f:
        cfg = _expand(tomllib.load(f))
    site = cfg.setdefault("site", {})
    state_dir = os.path.expanduser(site.get("state_dir", "~/.coo"))
    site.setdefault("state_dir", state_dir)
    for key, filename in (
        ("mailbox_root", "mailbox"),
        ("verdicts_file", "verdicts.jsonl"),
        ("decisions_log", "decisions-log.md"),
        ("kill_switch", "disabled"),
    ):
        site.setdefault(key, os.path.join(state_dir, filename))
    return cfg

def caps(cfg, repo):
    base = dict(cfg["repos"]["caps"]["default"])
    base.update(cfg["repos"]["caps"].get(repo, {}))
    return base

def slug(cfg, repo):
    return f'{cfg["site"]["org"]}/{repo}'

def killed(cfg):
    return os.path.exists(cfg["site"]["kill_switch"])

def opt(cfg, dotted, default=None):
    """Optional config value: opt(cfg, 'security.trusted_label', 'coo-approved')."""
    v = cfg
    for k in dotted.split("."):
        if not isinstance(v, dict) or k not in v:
            return default
        v = v[k]
    return v

def guard(cfg, who, dry=False):
    """Every tool that writes or deletes calls this first. Exit 7 when the kill switch exists (dry runs are exempt)."""
    if not dry and killed(cfg):
        sys.exit(f"{who}: STANDING DOWN, kill switch present ({cfg['site']['kill_switch']})")

if __name__ == "__main__":
    # python3 tools/coo_config.py get site.org
    if len(sys.argv) == 2 and sys.argv[1] in ("version", "--version"):
        print(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "VERSION")).read().strip())
    elif len(sys.argv) == 3 and sys.argv[1] == "get":
        v = load()
        for k in sys.argv[2].split("."):
            v = v[k]
        print(" ".join(v) if isinstance(v, list) else v)
    else:
        sys.exit("usage: coo_config.py get section.key")
