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

def markets_dir():
    """IB Vine 'Market Knowledge' cards, built as 'IB Vine Markets Set N' (Dana, 2026-12-21)."""
    return technicals_dir().parent / 'IB Vine Markets Sets'

def markets_data_dir():
    d = markets_dir() / '.data'
    d.mkdir(parents=True, exist_ok=True)
    return d

MARKET_CHIP = 'Market Knowledge'

def is_market(card):
    return MARKET_CHIP in card.get('chips', [])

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

def review_dir():
    """Review sets built from Dana's misses on request (practice-log skill): Technicals/Review Sets/."""
    return technicals_dir().parent / 'Review Sets'

def review_used():
    """fingerprint -> review set name, for every question in a review set's JSON (Review Sets/.data/*.json).
    IB Vine cards used there are skipped by the daily builders, like cards already in a Problem Set."""
    u = {}
    d = review_dir() / '.data'
    for f in sorted(d.glob('*.json')) if d.exists() else []:
        s = json.load(open(f))
        for q in s.get('questions', []):
            u.setdefault(fnv(q.get('ibvine_question') or q['q']), s.get('name', f.stem))
    return u
