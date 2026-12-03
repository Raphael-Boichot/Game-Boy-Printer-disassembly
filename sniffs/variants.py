"""Protocol variants used by each game in the Arduino captures (static: no emulator).

usage: python3 sniffs/variants.py CAPTURE_DIR > sniffs/variants.md
"""
import collections, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from parse_sniffs import parse, fields
import csv
rate = {r['capture']: r['link_rate'] for r in csv.DictReader(open(os.path.join(HERE, 'link_rate.csv'), encoding='utf-8'))}
d = sys.argv[1]
print('| Capture | Link | Packets | Data sizes (count) | Compressed | Print args (copies, margins, palette, exposure) | Busy polls / waits | Other |')
print('|---|---|---|---|---|---|---|---|')
for f in sorted(os.listdir(d)):
    meta, pk = parse(os.path.join(d, f))
    sizes = collections.Counter(); comp = 0; prn = []; cmds = collections.Counter(); polls_busy = 0; other = set()
    prev = None
    for lab, b in pk:
        x = fields(b); cmds[x['cmd']] += 1
        if x['cmd'] == 4:
            sizes[x['n']] += 1; comp += x['comp']
            if x['n'] and x['n'] % 640: other.add('data not a multiple of 640')
        if x['cmd'] == 2:
            prn.append(tuple(x['payload'][:4]))
            if not (prev and prev['cmd'] == 4 and prev['n'] == 0):
                other.add('PRINT not right after the empty DATA')
        if x['cmd'] == 0x0F and b[-2] == 0x81 and b[-1] & 0x02: polls_busy += 1
        if x['cmd'] == 4 and b[-2] == 0x81 and b[-1] & 0x02: other.add('DATA while busy')
        if x['cmd'] == 1 and b[-2] == 0x81 and b[-1] & 0x02: other.add('INIT while busy')
        if x['cmd'] == 8: other.add('BREAK')
        if x['cmd'] not in (1, 2, 4, 8, 15): other.add('command %02X' % x['cmd'])
        if b[-2:] == [0xFF, 0xFF]: other.add('FF FF reply')
        prev = x
    if not cmds[1]: other.add('no INIT')
    args = collections.Counter('%d, %02X, %02X, %02X' % a for a in prn)
    print('| %s | %s | %d | %s | %s | %s | %s | %s |' % (
        f[:-4].replace('_sniffer', '').replace('_sniff', ''), rate.get(f, '?'), len(pk),
        ', '.join('%d (%d)' % kv for kv in sorted(sizes.items())), 'yes (%d)' % comp if comp else 'no',
        '; '.join('%s%s' % (k, ' ×%d' % v if v > 1 else '') for k, v in args.items()),
        polls_busy if polls_busy else 'none (waits)', '; '.join(sorted(other))))
