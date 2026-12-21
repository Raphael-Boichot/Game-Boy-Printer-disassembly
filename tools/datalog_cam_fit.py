#!/usr/bin/env python3
"""Fit the paper mechanism (cam revolution, encoder period per session) to the real job ends (tools/datalog_jobs.py).

  tools/datalog_cam_fit.py JOBS.csv OUT.json CAM [CAM ...]      emulate every job kind with each cam revolution
  tools/datalog_cam_fit.py JOBS.csv OUT.json --score            score the cam values already in OUT.json

A job's length in the firmware is (fixed delays) + (encoder period) x (encoder pulses it needs). The pulse count
depends only on the job (bands, copies, margins) and on the cam revolution (encoder pulses per turn), so each job kind is
emulated once per cam value at 4 ms per pulse, giving its busy time T4 and its pulse count N. With an encoder period
p, the job then ends at T4 + (p - 4 ms) N. The motor speed differs from one session to another (not with the supply: the motor runs from the 5 V rail), so p may differ
(not within a session): for each session the score finds the range of p that puts every one of its jobs inside its real end
window, if there is one.
"""
import csv, json, os, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'emulator'))


def emulate(args):
    from gbprinter_emu import Printer, Link, MC_PER_S
    cam, copies, margins, bands = args
    rev8 = lambda v: int('{:08b}'.format(v)[::-1], 2)
    rom = open(os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()
    p = Printer(rom); p.cam_period = cam; p.run_ms(4000)
    L = Link(p, byte_us=1000)
    L.packet(0x01)
    for i in range(bands):
        L.packet(0x04, bytes([0x55]) * 640)
    L.packet(0x04); L.packet(0x02, bytes([copies, margins, 0xE4, 0x40]))
    t0, e0 = p.cyc, p.enc_pulses; seen = False; T = N = None
    while (p.cyc - t0) / MC_PER_S < 60:
        p.run_until(p.cyc + MC_PER_S // 1000)           # 1 ms steps
        b = rev8(p.m[0x7C]) & 0x02
        if b:
            seen = True
        elif seen:
            T = (p.cyc - t0) / MC_PER_S; N = p.enc_pulses - e0; break
    return '%d %d %02X %d' % (cam, copies, margins, bands), (T, N)


jobs = [r for r in csv.DictReader(open(sys.argv[1])) if r['last_busy_reply_s'] and r['first_idle_reply_s']]
out = sys.argv[2]
res = json.load(open(out)) if os.path.exists(out) else {}
if sys.argv[3] != '--score':
    kinds = sorted({(int(r['copies']), int(r['margins'], 16), int(r['bands'])) for r in jobs})
    todo = [(int(c), k[0], k[1], k[2]) for c in sys.argv[3:] for k in kinds if '%d %d %02X %d' % (int(c), *k) not in res]
    with ProcessPoolExecutor(2) as ex:
        for key, v in ex.map(emulate, todo):
            res[key] = v; json.dump(res, open(out, 'w'))
            print(key, v, flush=True)
    sys.exit(0)
# ---------------------------------------------------------------- score
cams = sorted({int(k.split()[0]) for k in res})
for cam in cams:
    ok_sessions = 0; lines = []
    for cap in sorted({r['capture'] for r in jobs}):
        lo, hi = 3.0, 5.0                                       # encoder period range, ms
        for r in (r for r in jobs if r['capture'] == cap):
            T4, N = res.get('%d %d %02X %d' % (cam, int(r['copies']), int(r['margins'], 16), int(r['bands'])), (None, None))
            if T4 is None:
                lo, hi = 1, 0; break
            a, b = float(r['last_busy_reply_s']), float(r['first_idle_reply_s'])
            # a < T4 + (p - 4e-3) N < b   ->  p in ((a - T4) / N + 4e-3, (b - T4) / N + 4e-3)
            lo = max(lo, ((a - T4) / N + 4e-3) * 1e3); hi = min(hi, ((b - T4) / N + 4e-3) * 1e3)
        ok = lo < hi; ok_sessions += ok
        lines.append('    %-34s %s' % (cap, 'encoder period %.3f-%.3f ms' % (lo, hi) if ok else 'no encoder period fits'))
    print('cam %d pulses: %d of %d sessions fit' % (cam, ok_sessions, len(lines)))
    if '-v' in sys.argv:
        print('\n'.join(lines))
