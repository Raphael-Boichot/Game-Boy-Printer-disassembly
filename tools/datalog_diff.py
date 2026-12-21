#!/usr/bin/env python3
"""Show the packets where a real-time replay (tools/replay_datalogs.py) differs from the real printer.

  tools/datalog_diff.py RESULT.json [context]
"""
import json, sys
NAME = {1: 'INIT', 2: 'PRINT', 4: 'DATA', 8: 'BREAK', 0x0F: 'INQ'}
if len(sys.argv) < 2:
    sys.exit(__doc__)
d = json.load(open(sys.argv[1])); ctx = int(sys.argv[2]) if len(sys.argv) > 2 else 2
rows = d['rows']; show = set()
for k, r in enumerate(rows):
    if r['bad_bytes']:
        show.update(range(max(0, k - ctx), min(len(rows), k + ctx + 1)))
last = None
for k in sorted(show):
    r = rows[k]
    if last is not None and k != last + 1: print('   ...')
    print('%5d %9.3f s %-5s n%4d %-12s real %02X %02X  emu %02X %02X %s' % (k, r['t'], NAME.get(r['cmd'], '%02X' % r['cmd']), r['L'],
          ' '.join('%02X' % v for v in r['args']), r['real'][0], r['real'][1], r['emu'][0], r['emu'][1],
          ('<< %d bytes, first at byte %d' % (r['bad_bytes'], r['first_bad'])) if r['bad_bytes'] else ''))
    last = k
print('prints:'); [print('  ', p) for p in d['prints']]
