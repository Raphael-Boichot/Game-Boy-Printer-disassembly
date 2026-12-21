#!/usr/bin/env python3
"""Fit the real job lengths: end of job = c + n x rev, n = bands + margin units (the firmware's count, cam turns of 288 encoder pulses).

  tools/datalog_mech_fit.py JOBS.csv OUT.csv

JOBS.csv from tools/datalog_jobs.py; only jobs whose end is bracketed by two polls at most 150 ms apart (games that
poll the busy bit); each job's end is taken at the middle of its window. One fixed delay c for all
sessions, one revolution time per session (the paper motor's speed differs between sessions). OUT.csv: per session, the
revolution time, the encoder period it gives at 288 pulses per turn (measured, hardware_tests/results/mechanism.md), the number of jobs and their residuals.
"""
import csv, sys
import numpy as np
if len(sys.argv) < 3:
    sys.exit(__doc__)
jobs = [r for r in csv.DictReader(open(sys.argv[1])) if r['last_busy_reply_s'] and r['first_idle_reply_s']]
# only games that poll the busy bit through the end of the job: a window wider than 150 ms means a pause, not a poll
jobs = [r for r in jobs if float(r['first_idle_reply_s']) - float(r['last_busy_reply_s']) <= 0.150]
caps = sorted({r['capture'] for r in jobs})
for r in jobs:
    m = int(r['margins'], 16); r['n'] = int(r['bands']) + (m >> 4) + (m & 15)
    r['mid'] = (float(r['last_busy_reply_s']) + float(r['first_idle_reply_s'])) / 2
A = np.array([[1.0] + [r['n'] if c == r['capture'] else 0.0 for c in caps] for r in jobs]); y = np.array([r['mid'] for r in jobs])
x = np.linalg.lstsq(A, y, rcond=None)[0]; e = y - A @ x
with open(sys.argv[2], 'w', newline='') as fh:
    w = csv.writer(fh, lineterminator='\n')
    w.writerow(['capture', 'revolution_s', 'encoder_ms_at_288', 'jobs', 'revolutions_per_job', 'rms_residual_ms', 'max_residual_ms'])
    for k, c in enumerate(caps):
        J = [i for i, r in enumerate(jobs) if r['capture'] == c]
        w.writerow([c, '%.4f' % x[k + 1], '%.3f' % (x[k + 1] / 288 * 1e3), len(J), ' '.join(str(n) for n in sorted({jobs[i]['n'] for i in J})),
                    '%.0f' % (np.sqrt(np.mean(e[J] ** 2)) * 1e3), '%.0f' % (np.abs(e[J]).max() * 1e3)])
print('fixed delay %.3f s; %d jobs, RMS residual %.0f ms, max %.0f ms; revolution %.3f to %.3f s'
      % (x[0], len(y), np.sqrt(np.mean(e * e)) * 1e3, np.abs(e).max() * 1e3, x[1:].min(), x[1:].max()))
