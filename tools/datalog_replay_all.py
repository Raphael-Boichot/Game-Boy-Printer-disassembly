#!/usr/bin/env python3
"""Replay every decoded real session through the firmware at real time (tools/replay_datalogs.py), two at a time.

  tools/datalog_replay_all.py DECODED_DIR MECH_FIT.csv OUT_DIR

Each session uses the encoder period fitted to its own polled job ends (tools/datalog_mech_fit.py, 288 pulses per cam
turn); a session with no polled job end keeps the emulator's 3.92 ms. Results already in OUT_DIR are kept (resume).
"""
import csv, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) < 4:
    sys.exit(__doc__)
dec, fit, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
enc = {r['capture']: r['encoder_ms_at_288'] for r in csv.DictReader(open(fit))}
names = sorted(f[:-10] for f in os.listdir(dec) if f.endswith('_bytes.npz'))


def one(n):
    o = os.path.join(out, n + '.json')
    if os.path.exists(o):
        return 'kept ' + n
    cmd = [sys.executable, os.path.join(HERE, 'replay_datalogs.py'), dec, n, o + '.part'] + (['--enc-ms', enc[n]] if n in enc else [])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode == 0:
        os.replace(o + '.part', o)
    return (r.stdout.strip() or r.stderr.strip()[-300:])


with ThreadPoolExecutor(2) as ex:
    for line in ex.map(one, sorted(names, key=lambda n: -os.path.getsize(os.path.join(dec, n + '_bytes.npz')))):
        print(line, flush=True)
print('ALL DONE')
