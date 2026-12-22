"""Print a JS array of fingerprints for every question already saved, to seed collector.js.
Technicals and markets share one list (a Market Knowledge card already used in a technical set never comes back
as a markets card, and the other way round). --behavioral prints the behavioral list instead."""
import json, sys
from common import data_dir, markets_data_dir, behaviorals_dir, fnv, review_used
dirs = [behaviorals_dir() / '.data'] if '--behavioral' in sys.argv else [data_dir(), markets_data_dir()]
hs = sorted({fnv(c['question']) for d in dirs for f in d.glob('set*.json') for c in json.load(open(f))}
            | (set() if '--behavioral' in sys.argv else set(review_used())))
print(json.dumps(hs))
