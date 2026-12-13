"""Print a JS array of fingerprints for every question already saved, to seed collector.js."""
import json, sys
from common import data_dir, technicals_dir, fnv
d = technicals_dir().parent / 'Behaviorals' / '.data' if '--behavioral' in sys.argv else data_dir()
hs = sorted({fnv(c['question']) for f in d.glob('set*.json') for c in json.load(open(f))})
print(json.dumps(hs))
