"""Pan Docs' Game Boy Printer page (gbdev) against the firmware: the cases of Printer_protocol.md section 17 that
the earlier checks (claims.py, strobe_check.py) do not already run.

usage: python3 pandocs_check.py [ROM] > pandocs_output.txt     (about 5 minutes)
"""
import copy, sys
from gbprinter_emu import Printer, Link

import os
rom = open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()
EARLY = Printer(rom); EARLY.run_ms(500)
BOOT = copy.deepcopy(EARLY); BOOT.run_ms(2500)
BAND = bytes([0x55, 0x33] * 320)


def fresh():
    p = copy.deepcopy(BOOT); return p, Link(p)


def st(r):
    return '%02X %02X' % (r[-2], r[-1])


def job(p, L, bands=1):
    L.packet(1)
    for _ in range(bands):
        L.packet(4, BAND)
    L.packet(4); L.packet(2, bytes([1, 0x00, 0xE4, 0x40]))
    p.run_ms(100)
    while L.packet(0x0F)[-1] & 2:
        p.run_ms(50)


# 1. Detection: a status packet 0.5 s after power-on, during the start-up homing
p = copy.deepcopy(EARLY); L = Link(p)
print('1 detection 0.5 s after power-on: reply %s; at 3 s: %s' % (st(L.packet(0x0F)), st(fresh()[1].packet(0x0F))))

# 2. The reply to Init is the status from before Init: after a finished job it shows 0x04
p, L = fresh(); job(p, L)
print('2 after a finished job: status %s, Init %s, status %s' % (st(L.packet(0x0F)), st(L.packet(1)), st(L.packet(0x0F))))

# 3. A status poll is not a no-op: while idle it clears "unprocessed data" (0x08)
p, L = fresh()
a = L.packet(1); b = L.packet(4, BAND); p.run_ms(20); c = L.packet(0x0F); d = L.packet(0x0F); e = L.packet(4, BAND); p.run_ms(20)
f = L.packet(4); g = L.packet(0x0F)
print('3 Init %s, data %s, status %s, status %s, data %s, empty data %s, status %s' % tuple(map(st, (a, b, c, d, e, f, g))))

# 4. Print without the empty data packet: packet error in the Print reply, nothing prints
p, L = fresh(); L.packet(1); L.packet(4, BAND); p.run_ms(20); a = L.packet(2, bytes([1, 0, 0xE4, 0x40])); p.run_ms(200); b = L.packet(0x0F)
print('4 Print with no empty data packet: reply %s, status 200 ms later %s' % (st(a), st(b)))

# 5. Sixteen 0x00 bytes after a job, and while printing
p, L = fresh(); job(p, L)
a = L.packet(0x0F); z = L.packet(None, raw=[0] * 16); p.run_ms(20); b = L.packet(0x0F)
print('5a after a job: status %s, 16 x 0x00 -> printer sent %s, status %s' % (st(a), ' '.join('%02X' % x for x in sorted(set(z))), st(b)))
p, L = fresh(); L.packet(1); L.packet(4, BAND); L.packet(4); L.packet(2, bytes([1, 0x00, 0xE4, 0x40])); p.run_ms(200)
a = L.packet(0x0F); L.packet(None, raw=[0] * 16); seen = []
for k in range(400):                     # a status poll every 50 ms
    p.run_ms(50); s = st(L.packet(0x0F))
    if not seen or seen[-1][0] != s:
        seen.append([s, k * 0.05 + 0.05])
    if s == '81 04':
        break
print('5b while printing: status %s, 16 x 0x00, then polls every 50 ms: %s' % (st(a), ', '.join('%s from %.2f s' % (s, t) for s, t in seen)))

# 6. Data packets longer than 0x280 bytes: 0x3FF is accepted and stored
p, L = fresh(); L.packet(1); a = L.packet(4, bytes(0x3FF)); p.run_ms(50); b = L.packet(0x0F)
print('6 one data packet of 0x3FF bytes: reply %s, status %s, bytes stored %d' % (st(a), st(b), p.m[0x85] | p.m[0x86] << 8))

# 7. Ten bands: the tenth is acknowledged and not stored
p, L = fresh(); L.packet(1); r = [L.packet(4, BAND) for _ in range(10)]; p.run_ms(50)
print('7 ten 640-byte data packets: last reply %s, bytes stored %d (= %d bands, 160 x %d pixels)' % (
    st(r[-1]), p.m[0x85] | p.m[0x86] << 8, (p.m[0x85] | p.m[0x86] << 8) // 640, (p.m[0x85] | p.m[0x86] << 8) // 40))

# 8. Exposure: median strobe on-time at exposure 0x00 and 0x7F against 0x40 (two-band pictures, strobe_check.py's method)
src = open('strobe_check.py').read(); exec(src[src.index('def tile'):src.index('for temp in')])
for temp in (0x40, 0x80):
    for col, name in ((3, 'black'), (2, 'dark grey'), (1, 'light grey')):
        r = {}
        for e in (0x00, 0x40, 0x7F):
            s = sorted(run(col, temp, bands=2, expo=e)[0]); r[e] = s[len(s) // 2]
        print('8 head ADC %02X %-10s on-time 0x00 %.2f ms, 0x40 %.2f ms, 0x7F %.2f ms: %+.0f %% / %+.0f %%' % (
            temp, name, r[0], r[0x40], r[0x7F], 100 * (r[0] / r[0x40] - 1), 100 * (r[0x7F] / r[0x40] - 1)))
