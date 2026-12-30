import importlib.util, os, sys
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools")
sys.path.insert(0, TOOLS)

def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(TOOLS, name + ".py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def cfg_for(tmp, **extra):
    """A minimal config dict rooted in a temp dir."""
    d = {"site": {"org": "your-org", "repos_root": os.path.join(tmp, "src"), "state_dir": os.path.join(tmp, "state"),
                  "mailbox_root": os.path.join(tmp, "mail"), "verdicts_file": os.path.join(tmp, "verdicts.jsonl"),
                  "decisions_log": os.path.join(tmp, "decisions.md"), "kill_switch": os.path.join(tmp, "disabled")},
         "repos": {"names": ["product-a"]}}
    d.update(extra); return d

def toml_for(cfg, extra=""):
    s = cfg["site"]
    return ('[site]\n' + "".join(f'{k} = "{v}"\n' for k, v in s.items()) + '[repos]\nnames = ["product-a"]\n'
            '[repos.caps.default]\nauthor_live = 1\n[lanes]\nspawn_cmd = "true"\nlist_cmd = "true"\n' + extra)
