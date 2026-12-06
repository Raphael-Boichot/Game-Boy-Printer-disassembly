#!/usr/bin/env python3
"""Rebuild the pictures a game sent to the printer, from a decoded capture.

  tools/datalog_images.py real_datalogs/decoded/NAME_bytes.npz OUT_DIR [SCALE]

Every data packet with a good checksum (decompressed when the compression flag is set) is collected
from the last Init or Print; at each Print the collected tiles (20 per row, 16 bytes each, 2 bits per
pixel) are drawn with that Print's palette (0x00 = no remapping) and saved as OUT_DIR/NAME_print_N.png,
SCALE times larger (default 2). These are the data the game sent, not a scan of the paper.
"""
import os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_datalogs import packets

SHADE = (255, 170, 85, 0)


def unrle(d):
    out, i = [], 0
    while i < len(d):
        c = d[i]; i += 1
        if c < 0x80:
            out += list(d[i:i + c + 1]); i += c + 1
        else:
            out += [d[i]] * (c - 0x7E); i += 1
    return out


def draw(data, palette):
    n = len(data) // 16
    img = np.zeros((n // 20 * 8, 160), np.uint8)
    for t in range(n // 20 * 20):
        for y in range(8):
            lo, hi = data[t * 16 + 2 * y], data[t * 16 + 2 * y + 1]
            for x in range(8):
                v = (lo >> (7 - x)) & 1 | ((hi >> (7 - x)) & 1) << 1
                img[t // 20 * 8 + y, t % 20 * 8 + x] = SHADE[(palette >> 2 * v) & 3]
    return img


if __name__ == '__main__':
    src, out = sys.argv[1:3]
    scale = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    name = os.path.basename(src)[:-len('_bytes.npz')]
    B = dict(np.load(src)); pk, _ = packets(B); so = B['sout']
    os.makedirs(out, exist_ok=True)
    data, k = [], 0
    for p in pk:
        payload = list(so[p['i'] + 6:p['i'] + 6 + p['L']])
        if p['cmd'] == 1:
            data = []
        elif p['cmd'] == 4 and p['L'] and p['ok']:
            data += unrle(payload) if p['comp'] else payload
        elif p['cmd'] == 2 and p['ok'] and data:
            k += 1
            img = draw(data, payload[2] if len(payload) > 2 and payload[2] else 0xE4)
            f = os.path.join(out, '%s_print_%d.png' % (name, k))
            Image.fromarray(img).resize((160 * scale, img.shape[0] * scale), Image.NEAREST).save(f)
            print('%s: %d bytes at %.1f s, Print %s' % (f, len(data), p['t'], ' '.join('%02X' % x for x in payload)))
            data = []
