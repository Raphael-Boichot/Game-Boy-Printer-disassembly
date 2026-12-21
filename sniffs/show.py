"""Print a replay result packet by packet: python3 sniffs/show.py RESULT.json [first] [last]"""
import json, sys
NAMES = {1: 'INIT', 2: 'PRNT', 4: 'DATA', 8: 'BRK', 15: 'INQY'}
if len(sys.argv) < 2:
    sys.exit(__doc__)
d = json.load(open(sys.argv[1])); a = int(sys.argv[2]) if len(sys.argv) > 2 else 0; b = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
print(d['capture'], d['meta'].get('NOTE', '')); print('prints:', d['prints'])
for r in d['rows'][a:b + 1]:
    print('%4d %-5s c%d n%4d %-14s real %s  emu %s %s %s %s' % (r['i'], NAMES.get(r['cmd'], '%02X' % r['cmd']), r['comp'], r['n'],
          ' '.join('%02X' % v for v in r['args']), ' '.join('%02X' % v for v in r['real']), ' '.join('%02X' % v for v in r['emu']),
          '' if r['same'] else '<<', ('silence %.0f' % r['silence_ms']) if r['silence_ms'] else '', ('waited %.0f' % r.get('wait_ms', 0)) if r.get('wait_ms') else ''))
