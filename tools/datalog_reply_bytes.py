#!/usr/bin/env python3
"""Count the first reply byte of every packet in every capture (the games of real_datalogs/ and the hardware tester).

  tools/datalog_reply_bytes.py [DECODED_DIR] OUT.csv

DECODED_DIR holds the *_bytes.npz files of tools/real_datalogs.py (default real_datalogs/decoded; they are not in git,
so run that tool first in a fresh clone).

The firmware puts only 0x00, 0xFF and 0x81 + status in the serial buffer; any other first reply byte is a damaged
one (Printer_protocol.md sections 3 and 16). Quoted in section 3.
"""
import csv, glob, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
from real_datalogs import decode_bytes, packets
if len(sys.argv) not in (2, 3):
    sys.exit(__doc__)
dec = sys.argv[1] if len(sys.argv) == 3 else os.path.join(ROOT, 'real_datalogs', 'decoded')
npz = sorted(glob.glob(os.path.join(dec, '*_bytes.npz')))
if not npz:
    sys.exit('no *_bytes.npz in %s: run tools/real_datalogs.py first' % dec)
count = {}
for f in npz:
    pk, _ = packets(dict(np.load(f)))
    for p in pk:
        count[p['r1']] = count.get(p['r1'], 0) + 1
for f in sorted(glob.glob(os.path.join(ROOT, 'hardware_tests', 'captures', '*.sal'))):
    pk, _ = packets(decode_bytes(f)[0])
    for p in pk:
        count[p['r1']] = count.get(p['r1'], 0) + 1
with open(sys.argv[-1], 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['first_reply_byte', 'packets'])
    for b, n in sorted(count.items(), key=lambda x: -x[1]):
        w.writerow(['%02X' % b, n])
print(open(sys.argv[-1]).read())
