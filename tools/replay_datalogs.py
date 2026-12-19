#!/usr/bin/env python3
"""Replay the decoded real sessions (tools/real_datalogs.py) through the firmware, at the real time of every byte.

  tools/replay_datalogs.py DECODED_DIR NAME OUT.json [--enc-ms 3.92] [--cam 288]

The emulated printer (emulator/gbprinter_emu.py) boots for 3 s (power-on homing done); then every Game Boy byte of the
capture is clocked in at its real end time (start of its first bit + 8 bit periods), shifted so that the first byte comes
1 s after the boot. The byte the printer shifts out at the same time is compared with the real SIN byte, for every byte,
not only the two reply bytes. Nothing is steered: the timing is the capture's own. The result lists the bytes that
differ, the busy span of every print in both, and the printer's internal status after each packet.
"""
import argparse, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'emulator')); sys.path.insert(0, HERE)
from gbprinter_emu import Printer, MC_PER_S
from real_datalogs import packets

ap = argparse.ArgumentParser(); ap.add_argument('dec'); ap.add_argument('name'); ap.add_argument('out')
ap.add_argument('--enc-ms', type=float, default=None); ap.add_argument('--cam', type=int, default=None)
a = ap.parse_args()
B = dict(np.load(os.path.join(a.dec, a.name + '_bytes.npz')))
rom = open(os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()
p = Printer(rom)
if a.enc_ms: p.enc_period_ms = a.enc_ms
if a.cam: p.cam_period = a.cam
p.run_ms(3000)
base = p.cyc + MC_PER_S - int(B['t'][0] * MC_PER_S)          # capture time 0 -> emulator cycle
emu = np.zeros(len(B['t']), int)
for k in range(len(B['t'])):
    end = B['t'][k] + 8 * B['bit_us'][k] / 1e6
    p.run_until(base + int(end * MC_PER_S))
    emu[k] = p.exchange(int(B['sout'][k]))
pk, _ = packets(B)
real = B['sin']
diff = np.nonzero(emu != real)[0]
rows = []
for q in pk:
    i, e = q['i'], q['e']
    bad = [int(x) for x in diff[(diff >= i) & (diff < e)]]
    rows.append(dict(t=q['t'], cmd=q['cmd'], L=q['L'], args=q['args'], real=[int(real[e - 2]), int(real[e - 1])],
                     emu=[int(emu[e - 2]), int(emu[e - 1])], bad_bytes=len(bad), first_bad=(bad[0] - i) if bad else None))
# busy spans of every print, real and emulated: from PRINT to the last reply with busy (0x02), before the next PRINT
prints = []
for j, r in enumerate(rows):
    if r['cmd'] != 2:
        continue
    nxt = next((k for k in range(j + 1, len(rows)) if rows[k]['cmd'] == 2), len(rows))
    def last_busy(side):
        b = [rows[k]['t'] for k in range(j + 1, nxt) if rows[k][side][0] == 0x81 and rows[k][side][1] & 0x02]
        return (b[-1] - r['t']) if b else None
    prints.append(dict(t=r['t'], args=r['args'], real_busy_s=last_busy('real'), emu_busy_s=last_busy('emu')))
json.dump(dict(name=a.name, bytes=len(real), differ=len(diff), packets=len(rows), packets_differ=sum(1 for r in rows if r['bad_bytes']),
               enc_ms=p.enc_period_ms, cam=p.cam_period, rows=rows, prints=prints), open(a.out, 'w'))
print('%-34s %6d bytes, %d differ; %d packets, %d with a difference; %d prints' % (a.name, len(real), len(diff), len(rows),
      sum(1 for r in rows if r['bad_bytes']), len(prints)))
