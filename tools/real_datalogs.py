#!/usr/bin/env python3
"""Decode the owner's logic-analyser captures of real Game Boy <-> printer sessions (real_datalogs/*.sal, 2026-12-05).

  tools/real_datalogs.py [--dir real_datalogs] [--out real_datalogs/decoded] [--only NAME]

Channels (the owner): SOUT (0) = Game Boy -> printer, SIN (1) = printer -> Game Boy, CLOCK (2), sampled at 24 MHz.
tools/sal_read.py (from the camera disassembly) gives the transitions. A bit is read on SOUT and SIN just before each rising
clock edge (as tools/real_link_logs.py of the camera disassembly does; the printer's sync bytes $88 $33 come out right).
The rising edges are cut into runs wherever the clock stays still for more than 3 bit periods; a run of 8 k edges is k bytes.
Writes in --out, per capture:
  NAME_bytes.npz     t (s, first clock edge of each byte), sout, sin, bit_us (bit period of each byte)
  NAME_packets.csv   one row per packet: start time, command, compression, length, checksum good, the printer's two replies,
                     duration, the longest gap between two bytes inside the packet, the silence before it (end of the previous byte)
and summary.csv (one row per capture). Bytes outside packets (a lone byte, a sync error) are counted in the summary.
"""
import argparse, csv, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import sal_read as S

NAME = {1: 'INIT', 2: 'PRINT', 4: 'DATA', 8: 'BREAK', 0x0F: 'INQUIRY'}


def decode_bytes(path):
    c = S.load(path); R = c['rate']; ch = c['ch']
    T = ch[2][1]; lv = S.level_at(ch[2], T); rise = T[lv == 1]
    if len(rise) < 8:
        return dict(t=np.zeros(0), sout=np.zeros(0, int), sin=np.zeros(0, int), bit_us=np.zeros(0)), 0
    d = np.diff(rise)
    bit = np.median(d)                                   # most edges are inside bytes
    cut = np.nonzero(d > 3 * bit)[0] + 1
    st = np.concatenate([[0], cut]); en = np.concatenate([cut, [len(rise)]])
    t, so, si, bu = [], [], [], []; odd = 0
    lvl0 = S.level_at(ch[0], rise - 2); lvl1 = S.level_at(ch[1], rise - 2)
    for s, e in zip(st, en):
        n = e - s
        if n % 8:
            odd += n; continue
        for k in range(s, e, 8):
            t.append(rise[k] / R)
            so.append(int(''.join(map(str, lvl0[k:k + 8])), 2)); si.append(int(''.join(map(str, lvl1[k:k + 8])), 2))
            bu.append((rise[k + 7] - rise[k]) / 7 / R * 1e6)
    return dict(t=np.array(t), sout=np.array(so), sin=np.array(si), bit_us=np.array(bu)), odd


def packets(B):
    t, so, si, bu = B['t'], B['sout'], B['sin'], B['bit_us']
    pk = []; i = 0; stray = 0; n = len(t)
    while i < n - 9:
        if so[i] == 0x88 and so[i + 1] == 0x33:
            cmd, comp, lo, hi = (int(so[i + k]) for k in (2, 3, 4, 5)); L = lo | hi << 8; e = i + 6 + L + 4
            if e > n:
                break
            cs = int(so[i + 6 + L]) | int(so[i + 7 + L]) << 8
            ok = (cmd + comp + lo + hi + int(so[i + 6:i + 6 + L].sum())) & 0xFFFF == cs
            byte_s = 8 * bu[i:e] / 1e6
            gaps = t[i + 1:e] - (t[i:e - 1] + byte_s[:-1])       # silence between the end of a byte and the start of the next
            before = t[i] - (t[i - 1] + 8 * bu[i - 1] / 1e6) if i else None
            pk.append(dict(i=i, e=e, t=t[i], cmd=cmd, comp=comp, L=L, ok=ok, r1=int(si[e - 2]), st=int(si[e - 1]),
                           dur=t[e - 1] + byte_s[-1] - t[i], maxgap=gaps.max() if len(gaps) else 0, before=before,
                           args=[int(x) for x in so[i + 6:i + 10]] if cmd != 4 else []))
            i = e
        else:
            stray += 1; i += 1
    return pk, stray


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--dir', default=os.path.join(ROOT, 'real_datalogs'))
    ap.add_argument('--out'); ap.add_argument('--only'); a = ap.parse_args()
    out = a.out or os.path.join(a.dir, 'decoded'); os.makedirs(out, exist_ok=True)
    rows = []
    for f in sorted(os.listdir(a.dir)):
        if not f.endswith('.sal') or (a.only and a.only not in f):
            continue
        name = f[:-4]
        B, odd = decode_bytes(os.path.join(a.dir, f))
        np.savez_compressed(os.path.join(out, name + '_bytes.npz'), **B)
        pk, stray = packets(B)
        with open(os.path.join(out, name + '_packets.csv'), 'w', newline='') as fh:
            w = csv.writer(fh, lineterminator='\n')
            w.writerow(['t_s', 'command', 'name', 'compression', 'length', 'checksum_good', 'reply_1', 'status', 'duration_ms',
                        'max_gap_in_packet_ms', 'silence_before_ms', 'print_args'])
            for p in pk:
                w.writerow(['%.6f' % p['t'], '%02X' % p['cmd'], NAME.get(p['cmd'], '?'), p['comp'], p['L'], int(p['ok']),
                            '%02X' % p['r1'], '%02X' % p['st'], '%.3f' % (p['dur'] * 1e3), '%.3f' % (p['maxgap'] * 1e3),
                            '%.3f' % (p['before'] * 1e3) if p['before'] is not None else '', ' '.join('%02X' % v for v in p['args'])])
        bus = B['bit_us']
        rows.append([name, len(B['t']), len(pk), sum(p['ok'] for p in pk), stray, odd, '%.1f' % np.median(bus) if len(bus) else '',
                     '%.3f' % (max(p['maxgap'] for p in pk) * 1e3) if pk else '', sum(p['cmd'] == 2 for p in pk)])
        print('%-36s %6d bytes, %4d packets (%d good checksums), %d stray bytes, %d odd edges, bit %s us, longest gap in a packet %s ms'
              % tuple(rows[-1][:8]), flush=True)
    with open(os.path.join(out, 'summary.csv'), 'w', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(['capture', 'bytes', 'packets', 'checksums_good', 'stray_bytes', 'odd_clock_edges', 'bit_period_us', 'longest_gap_in_packet_ms', 'prints'])
        w.writerows(rows)
