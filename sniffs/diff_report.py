"""Group the differences of replay_sniffs.py results: python3 sniffs/diff_report.py RESULT.json..."""
import json, sys, collections
NAMES = {1: 'INIT', 2: 'PRNT', 4: 'DATA', 8: 'BRK', 15: 'INQY'}
pat = collections.Counter(); ex = {}
if len(sys.argv) < 2:
    sys.exit(__doc__)
for f in sys.argv[1:]:
    d = json.load(open(f))
    rows = d['rows']
    for k, r in enumerate(rows):
        if r['same']:
            continue
        prev = rows[k - 1] if k else None
        kind = '%s%s real %s emu %s | prev %s real %s' % (NAMES.get(r['cmd'], '%02X' % r['cmd']), '(empty)' if r['cmd'] == 4 and r['n'] == 0 else '',
              ' '.join('%02X' % v for v in r['real']), ' '.join('%02X' % v for v in r['emu']),
              NAMES.get(prev['cmd'], '?') if prev else '-', ' '.join('%02X' % v for v in prev['real']) if prev else '')
        pat[kind] += 1
        ex.setdefault(kind, []).append('%s #%d' % (d['capture'][:30], r['i']))
for kind, n in pat.most_common():
    print('%4d  %s   e.g. %s' % (n, kind, ', '.join(sorted(set(ex[kind]))[:3])))
