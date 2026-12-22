"""Shared paths and the question fingerprint (must match collector.js)."""
import json, os, re
from pathlib import Path

def repo_root():
    p = Path(__file__).resolve()
    for d in [p, *p.parents]:
        if (d / '.claude-plugin' / 'marketplace.json').exists():
            return d
    raise SystemExit('repo root not found')

def technicals_dir():
    prof = json.load(open(repo_root() / 'private' / 'profile.json'))
    return Path(os.path.expanduser(prof['career_root'])) / 'Technicals' / 'IB Vine Problem Sets'

def behaviorals_dir():
    return technicals_dir().parents[1] / 'Behaviorals' / 'IB Vine Behavioral Sets'

def data_dir():
    d = technicals_dir() / '.data'
    d.mkdir(parents=True, exist_ok=True)
    return d

def norm(q):
    return re.sub(r'[^a-z0-9]+', ' ', q.lower()).strip()

def fnv(q):
    h = 0x811c9dc5
    for ch in norm(q).encode():
        h = ((h ^ ch) * 0x01000193) & 0xffffffff
    return format(h, '08x')
