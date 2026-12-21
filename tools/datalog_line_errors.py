#!/usr/bin/env python3
"""Count the printer's serial-output errors in the decoded real sessions (tools/real_datalogs.py).

  tools/datalog_line_errors.py DECODED_DIR

The firmware sends 0x00 for every byte of a packet except the two reply bytes (0x81, status), and 0xFF in sync-loss
mode (section 9). Any other byte on SIN is an error of the line or of the printer's serial port. Each packet is classed
by the busy bit of its own reply (while printing / idle) and each session by its link rate (bit period).
A reply byte 0x81 read as 0x01, 0xC0 or 0x40 (with the status shifted) is counted too.
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from real_datalogs import packets
if len(sys.argv) < 2:
    sys.exit(__doc__)
d = sys.argv[1]
tot = {}
for f in sorted(os.listdir(d)):
    if not f.endswith('_bytes.npz'):
        continue
    B = dict(np.load(os.path.join(d, f))); pk, _ = packets(B); si = B['sin']
    rate = 'double' if np.median(B['bit_us']) < 90 else 'normal'
    n = dict(busy_pk=0, idle_pk=0, busy_err=0, idle_err=0, busy_rep=0, idle_rep=0)
    prev_ff = False
    for p in pk:
        busy = p['r1'] == 0x81 and p['st'] & 0x02 or p['r1'] in (0x01, 0x40, 0xC0)
        body = si[p['i']:p['e'] - 2]
        if p['r1'] == 0xFF or prev_ff:                  # sync-loss mode: 0xFF is right
            prev_ff = p['r1'] == 0xFF; continue
        k = 'busy' if busy else 'idle'
        n[k + '_pk'] += 1; n[k + '_err'] += int((body != 0).sum()); n[k + '_rep'] += int(p['r1'] != 0x81)
    print('%-34s %-6s printing: %4d packets, %3d stray bytes, %3d bad 0x81 | idle: %5d packets, %3d stray bytes, %3d bad 0x81'
          % (f[:-10], rate, n['busy_pk'], n['busy_err'], n['busy_rep'], n['idle_pk'], n['idle_err'], n['idle_rep']))
    for k, v in n.items():
        tot.setdefault((rate, k), 0); tot[(rate, k)] += v
for rate in ('normal', 'double'):
    print('%s speed: printing %d packets, %d stray bytes, %d bad 0x81; idle %d packets, %d stray bytes, %d bad 0x81' % (rate,
          tot.get((rate, 'busy_pk'), 0), tot.get((rate, 'busy_err'), 0), tot.get((rate, 'busy_rep'), 0),
          tot.get((rate, 'idle_pk'), 0), tot.get((rate, 'idle_err'), 0), tot.get((rate, 'idle_rep'), 0)))
