#!/usr/bin/env python3
"""List every print job of the decoded real sessions with the time window in which the real job ended.

  tools/datalog_jobs.py DECODED_DIR OUT.csv

For each accepted PRINT (reply 0x81, and a later reply with busy): the data before it (back to the previous PRINT or INIT)
gives the bands the printer prints (compressed packets are decoded and padded to whole 640-byte slots, as the firmware
does, section 7); the PRINT arguments give copies and margins. The end of the job lies between the end of the last packet
whose reply still shows busy (0x02) and the end of the first later packet whose reply does not; times are seconds after
the end of the PRINT packet. Replies that are not 0x81 + status (FF FF, or 01 / 40 83 while printing) are skipped.
"""
import csv, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from real_datalogs import packets


def rle_len(data):
    """decoded length of one compressed packet (section 7), before padding"""
    n = i = 0
    while i < len(data):
        c = data[i]; i += 1
        if c < 0x80:
            n += c + 1; i += c + 1
        else:
            n += c - 0x7E; i += 1
    return n


if len(sys.argv) < 3:
    sys.exit(__doc__)
dec, out = sys.argv[1], sys.argv[2]
rows = []
for f in sorted(os.listdir(dec)):
    if not f.endswith('_bytes.npz'):
        continue
    name = f[:-10]; B = dict(np.load(os.path.join(dec, f))); pk, _ = packets(B)
    so = B['sout']
    nbytes = 0
    for k, p in enumerate(pk):
        end = p['t'] + p['dur']
        if p['cmd'] == 1:
            nbytes = 0
        elif p['cmd'] == 4 and p['L'] and p['ok']:
            data = [int(x) for x in so[p['i'] + 6:p['i'] + 6 + p['L']]]
            if p['comp']:
                n = rle_len(data); nbytes += -(-n // 640) * 640           # padded to whole slots
            else:
                nbytes += p['L']
        elif p['cmd'] == 2 and p['r1'] == 0x81 and len(p['args']) == 4:
            last_busy = first_idle = None; busy_seen = False
            for q in pk[k + 1:]:
                if q['r1'] != 0x81:
                    continue
                qe = q['t'] + q['dur'] - end
                if q['st'] & 0x02:
                    busy_seen = True; last_busy = qe
                elif busy_seen:
                    first_idle = qe; break
                if q['cmd'] == 2:
                    break
            copies, margins = p['args'][0], p['args'][1]
            bands = min(-(-nbytes // 640), 9)
            rows.append([name, '%.4f' % end, copies, '%02X' % margins, bands, nbytes,
                         '%.4f' % last_busy if last_busy is not None else '', '%.4f' % first_idle if first_idle is not None else ''])
            nbytes = 0
with open(out, 'w', newline='') as fh:
    w = csv.writer(fh, lineterminator='\n')
    w.writerow(['capture', 'print_end_s', 'copies', 'margins', 'bands', 'data_bytes', 'last_busy_reply_s', 'first_idle_reply_s'])
    w.writerows(rows)
print('%d jobs, %d with a closed end window' % (len(rows), sum(1 for r in rows if r[6] and r[7])))
