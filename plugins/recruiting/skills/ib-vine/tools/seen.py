"""Print a JS array of fingerprints for every question already saved, to seed collector.js."""
import json
from common import data_dir, fnv
hs = sorted({fnv(c['question']) for f in data_dir().glob('set*.json') for c in json.load(open(f))})
print(json.dumps(hs))
