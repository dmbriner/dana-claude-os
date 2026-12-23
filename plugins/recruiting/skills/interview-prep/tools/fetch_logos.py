"""Logo library for Problem Set notebooks (Dana, 2026-12-23): every question shows its source's logo in a pill by the heading
and an "Asked at" row of the firms that reported it. Logos are pulled once into <Question Bank>/Logos/ and reused.
usage: fetch_logos.py [name ...]      (no names = every source + every firm in the banks, most-reported first)
       fetch_logos.py --top 40        (only the 40 most-reported firms + all sources)
Order per name: a manual file already in Logos/ (never overwritten) -> Wikidata's official logo (P154, checked against the firm's website) rendered from Commons (PNG,
600px) -> the firm's site icon (Google s2 favicons, 256px). Commons rate-limits hard, so requests are spaced out.
Writes Logos/logos.json: {"<name as it appears in the banks>": "<file>"}; aliases (J.P. Morgan / JPMorgan) share a file."""
import json, re, sys, time, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_question_bank import OUT  # noqa: E402

LOGOS = OUT / 'Logos'
MAP = LOGOS / 'logos.json'
UA = {'User-Agent': 'notebook-logo-fetch/1.0 (personal study notebook)'}
SOURCES = {'IB Vine': 'ibvine.io', 'UNC Finance Terminal': 'unc.edu', 'Wall Street Prep': 'wallstreetprep.com',
           'Mergers & Inquisitions': 'mergersandinquisitions.com', 'Breaking Into Wall Street': 'breakingintowallstreet.com',
           'Wall Street Mastermind': 'wallstreetmastermind.com', 'Wall Street Oasis': 'wallstreetoasis.com'}
# one canonical name per firm; the banks spell some of them several ways
ALIAS = {'JPMorgan': 'J.P. Morgan', 'Guggenheim': 'Guggenheim Partners', 'Greenhill': 'Greenhill & Co.', 'Moelis': 'Moelis & Co.',
         'Citigroup': 'Citi', 'BofA': 'Bank of America', 'Perella Weinberg Partners': 'Perella Weinberg'}
DOMAIN = {'Evercore': 'evercore.com', 'Moelis & Co.': 'moelis.com', 'J.P. Morgan': 'jpmorgan.com', 'Bank of America': 'bankofamerica.com',
          'Morgan Stanley': 'morganstanley.com', 'Goldman Sachs': 'goldmansachs.com', 'Citi': 'citi.com', 'Lazard': 'lazard.com',
          'FT Partners': 'ftpartners.com', 'PJT Partners': 'pjtpartners.com', 'Jefferies': 'jefferies.com', 'Guggenheim Partners': 'guggenheimpartners.com',
          'Greenhill & Co.': 'greenhill.com', 'Barclays': 'barclays.com', 'Centerview Partners': 'centerviewpartners.com', 'Houlihan Lokey': 'hl.com',
          'Credit Suisse': 'credit-suisse.com', 'Perella Weinberg': 'pwpartners.com', 'LionTree': 'liontree.com', 'Rothschild': 'rothschildandco.com',
          'M. Klein & Co.': 'mklein.com', 'Wells Fargo': 'wellsfargo.com', 'Qatalyst Partners': 'qatalyst.com', 'Roark Capital': 'roarkcapital.com',
          'Lincoln International': 'lincolninternational.com', 'Raine Group': 'raine.com', 'RBC': 'rbccm.com', 'UBS': 'ubs.com',
          'Deutsche Bank': 'db.com', 'William Blair': 'williamblair.com', 'Piper Sandler': 'pipersandler.com', 'Blackstone': 'blackstone.com',
          'KKR': 'kkr.com', 'Apollo': 'apollo.com', 'Carlyle': 'carlyle.com', 'Bain Capital': 'baincapital.com', 'Citadel': 'citadel.com',
          'Gordon Dyal & Co.': 'gordondyal.com', 'Truist': 'truist.com', 'Baird': 'rwbaird.com', 'Stifel': 'stifel.com', 'BMO': 'bmo.com',
          'Nomura': 'nomura.com', 'Mizuho': 'mizuhogroup.com', 'HSBC': 'hsbc.com', 'Macquarie': 'macquarie.com', 'Ares': 'aresmgmt.com', **SOURCES}


def canon(name): return ALIAS.get(name, name)


def slug(name): return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def firms_by_reports():
    c = Counter()
    for f, key in ((OUT / 'IB Vine Bank' / 'ibvine_bank.json', 'bank'), (OUT / 'UFS Bank' / 'ufs_bank.json', 'bank')):
        if not f.exists(): continue
        for card in json.load(open(f)):
            names = {card.get(key)} | {r.get('bank') for r in card.get('reports', [])}
            for n in names - {None, '', 'Unspecified'}: c[canon(n)] += 1
    return [n for n, _ in c.most_common()]


def get(url, timeout=25):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def _json(url):
    for attempt in range(4):
        try:
            return json.loads(get(url))
        except Exception as e:
            if '429' in str(e): time.sleep(20 * (attempt + 1)); continue
            return {}
    return {}


def commons(name):
    """The firm's official logo from Wikidata (P154 "logo image"), checked against its website (P856) so a namesake
    (BMO Center, Citi Handlowy) never slips in. Rendered as a 600px PNG from Wikimedia Commons."""
    dom = DOMAIN.get(name, '').split('.')[-2] if DOMAIN.get(name) else ''
    r = _json('https://www.wikidata.org/w/api.php?' + urllib.parse.urlencode(
        {'action': 'wbsearchentities', 'search': name, 'language': 'en', 'type': 'item', 'limit': 7, 'format': 'json'}))
    for hit in r.get('search', []):
        time.sleep(1.5)
        e = _json(f"https://www.wikidata.org/wiki/Special:EntityData/{hit['id']}.json").get('entities', {}).get(hit['id'], {})
        cl = e.get('claims', {})
        sites = [c['mainsnak'].get('datavalue', {}).get('value', '') for c in cl.get('P856', [])]
        logos = [c['mainsnak'].get('datavalue', {}).get('value', '') for c in cl.get('P154', [])]
        if not logos or (dom and not any(dom in str(x).lower() for x in sites)): continue
        time.sleep(2)
        try:
            return get('https://commons.wikimedia.org/wiki/Special:FilePath/' + urllib.parse.quote(logos[-1]) + '?width=600')
        except Exception:
            return None
    return None


def favicon(name):
    d = DOMAIN.get(name)
    if not d: return None
    try:
        b = get(f'https://www.google.com/s2/favicons?domain={d}&sz=256')
        return b if len(b) > 400 else None
    except Exception:
        return None


def main(args):
    LOGOS.mkdir(parents=True, exist_ok=True)
    M = json.load(open(MAP)) if MAP.exists() else {}
    args = [a for a in args if a != '--retry-icons']
    if args and args[0] == '--top': names = list(SOURCES) + firms_by_reports()[:int(args[1])]
    elif args: names = [canon(a) for a in args]
    else: names = list(SOURCES) + firms_by_reports()
    for n in names:
        if n in M and (LOGOS / M[n]).exists() and not ('--retry-icons' in sys.argv and '-icon' in M[n]): continue
        manual = [m for m in sorted(LOGOS.glob(slug(n) + '.*')) if '-icon' not in m.name]
        if manual: M[n] = manual[0].name; continue
        b = None if n in SOURCES else commons(n)   # sources: their site icon IS the brand mark
        kind = 'commons'
        if not b: b, kind = favicon(n), 'icon'
        if not b: print(f'  no logo: {n}'); continue
        ext = '.svg' if b.lstrip()[:5] in (b'<?xml', b'<svg ') else ('.jpg' if b[:3] == b'\xff\xd8\xff' else '.png')
        f = f'{slug(n)}{"" if kind == "commons" else "-icon"}{ext}'
        (LOGOS / f).write_bytes(b); M[n] = f; print(f'  {n}: {kind} -> {f}')
        json.dump(M, open(MAP, 'w'), indent=1, ensure_ascii=False)
        time.sleep(3 if kind == 'commons' else 0.5)
    for a, c in ALIAS.items():
        if c in M: M[a] = M[c]
    json.dump(M, open(MAP, 'w'), indent=1, ensure_ascii=False)
    print(f'{len(M)} names mapped in {MAP}')


if __name__ == '__main__':
    main(sys.argv[1:])
