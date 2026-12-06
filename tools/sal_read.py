#!/usr/bin/env python3
"""Read the owner's Saleae Logic 2 captures (.sal) without the Saleae software (2026-12-05).

Copied unchanged from the Game Boy Camera disassembly (tools/sal_read.py, commit 5128774), where it was reverse-engineered
and is maintained; this copy reads the printer sessions of real_datalogs/.

  tools/sal_read.py CAPTURE.sal                 a summary: channel names, sample rate, transitions per channel
  tools/sal_read.py CAPTURE.sal --csv OUT.csv   every transition: time_s, then the level of each channel after it

A .sal file is a zip: meta.json (channel names, sample rate, capture start) and one digital-N.bin per channel. The layout of
digital-N.bin is not documented by Saleae; this reader is reverse-engineered from the captures of the repository (link port and sensor bus) and checks
itself on every chunk (the decoded intervals of a chunk must add up to the chunk's length exactly):

  header   '<SALEAE>', int32 version (1), int32 type (100 = digital), u8 (1), f64 sample rate, u64 capture start (unix ms),
           f64 fractional ms, 11 bytes; the chunks start at offset 52
  chunk    u64 begin, u64 end (in units of rate / u, here 256 samples), u64 length (2000), u32 u (93,750 units per s), 3 bytes,
           u64 (1), u64 L, L bytes of intervals, u64 n, n x 20 bytes (the chunk's index: u64 sample offset, u64 payload
           byte offset, u32 level there; entry 0 = (0, 0, the chunk's initial level), then about one entry every 128 bytes), 1 byte (not after the last chunk)
  intervals  each interval (in samples) minus 1 is a variable-length number: first byte 0b0Cxxxxxx (6 value bits, C = more bytes),
           then bytes 0bCxxxxxxx (7 value bits, C = more bytes), most significant group first. The intervals of a chunk run from its
           begin to its end: a transition at each inner boundary, the level toggling at each; a chunk whose initial level differs
           from the previous chunk's final level starts with a transition on its first sample. The reader checks every index entry.
"""
import io, json, struct, sys, zipfile
import numpy as np


def _toks(p):
    """-> intervals, and the payload byte offset at which each interval starts"""
    i, out, at = 0, [], []
    while i < len(p):
        at.append(i); b = p[i]; i += 1; v = b & 0x3F; c = b & 0x40
        while c:
            b = p[i]; i += 1; v = (v << 7) | (b & 0x7F); c = b & 0x80
        out.append(v + 1)
    return out, at


def channel(raw):
    """digital-N.bin bytes -> (initial level, sample rate, int64 array of transition times in samples)"""
    assert raw[:8] == b'<SALEAE>' and struct.unpack_from('<ii', raw, 8) == (1, 100), 'not a Logic 2 digital channel'
    rate = struct.unpack_from('<d', raw, 17)[0]; s, T, init, lvl = 52, [], None, None
    while s < len(raw) - 1:
        b, e, _n = struct.unpack_from('<QQQ', raw, s); u = struct.unpack_from('<I', raw, s + 24)[0]
        L = struct.unpack_from('<Q', raw, s + 39)[0]; pay = raw[s + 47:s + 47 + L]; t = s + 47 + L
        nn = struct.unpack_from('<Q', raw, t)[0]
        idx = [struct.unpack_from('<QQI', raw, t + 8 + 20 * k) for k in range(nn)]   # (sample offset, transition number, level)
        s = t + 8 + 20 * nn + 1
        spu = int(round(rate / u)); tk, at = _toks(pay); c = np.cumsum(tk); pos = {a: j for j, a in enumerate(at)}
        assert c[-1] == (e - b) * spu, 'chunk %d-%d: intervals add up to %d, not %d' % (b, e, c[-1], (e - b) * spu)
        assert idx and idx[0][:2] == (0, 0), 'chunk %d: no initial level' % b
        first = idx[0][2]
        for off, k, lv in idx[1:]:                   # the index: at payload byte k, the time is off and the level lv
            j = pos[k]; assert c[j - 1] == off and lv == first ^ (j & 1), 'chunk %d: index entry %s disagrees' % (b, (off, k, lv))
        if init is None: init = first
        elif first != lvl: T.append(np.array([b * spu]))      # the level changed exactly on the chunk boundary
        T.append(b * spu + c[:-1]); lvl = first ^ ((len(c) - 1) & 1)
    assert s == len(raw) + 1, 'trailing bytes'          # the last chunk has no final byte
    return init, rate, (np.concatenate(T) if T else np.zeros(0)).astype(np.int64)


def load(path):
    """-> dict: names (list), rate, start_ms, ch = list of (initial level, transition sample array)"""
    z = zipfile.ZipFile(path); meta = json.loads(z.read('meta.json'))['data']
    rows = {r['channel']['deviceChannel']: r['name'] for r in meta['rowsSettings'] if r.get('type') == 'channel'}
    chans, rate = [], None
    for k in range(len(rows)):
        init, rate, T = channel(z.read('digital-%d.bin' % k)); chans.append((init, T))
    st = meta['captureStartTime']
    return dict(names=[rows[k] for k in range(len(rows))], rate=rate, start_ms=st['unixTimeMilliseconds'] + st['fractionalMilliseconds'], ch=chans)


def level_at(chan, samples):
    """level of one channel (initial, T) at the given sample times (after any transition at that very sample)"""
    init, T = chan; n = np.searchsorted(T, samples, side='right')
    return (init ^ (n & 1)).astype(np.uint8)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('sal'); ap.add_argument('--csv'); a = ap.parse_args()
    c = load(a.sal)
    print('%s: %.0f samples/s' % (a.sal, c['rate']))
    for k, (nm, (init, T)) in enumerate(zip(c['names'], c['ch'])):
        print('  ch %d %-10s initial %d, %8d transitions%s' % (k, nm, init, len(T), ', first %.6f s, last %.6f s' % (T[0] / c['rate'], T[-1] / c['rate']) if len(T) else ''))
    if a.csv:
        allT = np.unique(np.concatenate([T for _, T in c['ch']]))
        lv = [level_at(ch, allT) for ch in c['ch']]
        with open(a.csv, 'w') as f:
            f.write('time_s,' + ','.join(c['names']) + '\n')
            f.write('0,' + ','.join(str(i) for i, _ in c['ch']) + '\n')
            for j, t in enumerate(allT): f.write('%.9f,%s\n' % (t / c['rate'], ','.join(str(int(l[j])) for l in lv)))
        print('wrote', a.csv)
