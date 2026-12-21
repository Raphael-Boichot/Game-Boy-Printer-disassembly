#!/usr/bin/env python3
"""Measure the idle reset on the real printers: does "image data full" (0x04) survive a silence on the link?

  tools/datalog_idle_reset.py DECODED_DIR

For each pair of consecutive status packets (INQUIRY, INQUIRY) with replies 0x81 + status, where the printer is idle
(no 0x02) and the first reply shows 0x04, the silence between the end of the first packet and the start of the second is
taken, and the second reply tells whether 0x04 survived. Only status packets: an INIT, BREAK or DATA packet changes 0x04
itself (an INIT's own reply still shows it, being built before the command runs). The firmware: 13 ticks of 10.24 ms
without a byte, about 123-133 ms.
"""
import csv, os, sys
keep, drop = [], []
if len(sys.argv) < 2:
    sys.exit(__doc__)
d = sys.argv[1]
for f in sorted(os.listdir(d)):
    if not f.endswith('_packets.csv'):
        continue
    rows = list(csv.DictReader(open(os.path.join(d, f))))
    for a, b in zip(rows, rows[1:]):
        if a['reply_1'] != '81' or b['reply_1'] != '81' or a['name'] != 'INQUIRY' or b['name'] != 'INQUIRY':
            continue
        sa, sb = int(a['status'], 16), int(b['status'], 16)
        if not sa & 0x04 or sa & 0x02 or sb & 0x02:
            continue
        sil = float(b['silence_before_ms'])
        (keep if sb & 0x04 else drop).append((sil, f[:-12]))
keep.sort(); drop.sort()
print('0x04 kept after silences up to %.1f ms (%d cases, longest in %s)' % (keep[-1][0], len(keep), keep[-1][1]))
print('0x04 cleared after silences from %.1f ms (%d cases, shortest in %s)' % (drop[0][0], len(drop), drop[0][1]))
print('kept, longest five:', ['%.1f %s' % k for k in keep[-5:]])
print('cleared, shortest five:', ['%.1f %s' % k for k in drop[:5]])
