#!/usr/bin/env python3
"""Count, per routine, the emulator's reads and writes of a RAM range and the calls into a set of routines,
while the firmware prints one picture.

  python3 tools/trace_access.py START-END [START-END ...]

Each range (hex, inclusive) is reported separately. The routine of an access is the named routine
(symbols/rom_names.csv) that holds the instruction; a call into a StrobeA_RowNN / StrobeB_RowNN routine is
counted against the routine of the instruction before it. The run: power-on, Init, one data packet of
640 bytes (0x00-0xFF, 0x00-0xFF, 128 zeros), the empty data packet, Print (1 sheet, no margins, palette
0xE4, exposure 0x40), then status polls every 100 ms for 4 s.

Example (the column double buffer, section 8): python3 tools/trace_access.py 0260-02DF 02E0-035F 0360-03A5 03A6-03EB
"""
import bisect, csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'emulator'))
import gbprinter_emu as G
if len(sys.argv) < 2:
    sys.exit(__doc__)
ranges = [tuple(int(x, 16) for x in r.split('-')) for r in sys.argv[1:]]
rows = sorted((int(r['addr'], 16), r['name']) for r in csv.DictReader(open(os.path.join(ROOT, 'symbols', 'rom_names.csv'))))
addrs = [a for a, _ in rows]; names = [n for _, n in rows]
owner = lambda pc: names[bisect.bisect_right(addrs, pc) - 1] if pc >= addrs[0] else '?'
rowstart = {a: n[:7] for a, n in rows if n.startswith(('StrobeA_Row', 'StrobeB_Row'))}
acc, calls, prev = {}, {}, [0]
o_rd, o_wr, o_step = G.Printer.rd, G.Printer.wr, G.Printer.step

def note(self, a, kind):
    for r in ranges:
        if r[0] <= a <= r[1]:
            k = ('%04X-%04X' % r, kind, owner(self.pc)); acc[k] = acc.get(k, 0) + 1

def rd(self, a):
    note(self, a, 'read'); return o_rd(self, a)

def wr(self, a, v):
    note(self, a, 'write'); return o_wr(self, a, v)

def step(self):
    if self.pc in rowstart:
        k = (owner(prev[0]), rowstart[self.pc]); calls[k] = calls.get(k, 0) + 1
    prev[0] = self.pc
    return o_step(self)
G.Printer.rd, G.Printer.wr, G.Printer.step = rd, wr, step

p = G.Printer(open(os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()); p.run_ms(2000); L = G.Link(p)
L.packet(0x01); L.packet(0x04, bytes(range(256)) * 2 + bytes(128)); L.packet(0x04); L.packet(0x02, bytes([1, 0, 0xE4, 0x40]))
for _ in range(40):
    p.run_ms(100); L.packet(0x0F)
for k in sorted(acc):
    print('%s  %-5s  %-24s %6d' % (k + (acc[k],)))
print()
for k in sorted(calls):
    print('call into %s_RowNN from %-24s %6d' % (k[1], k[0], calls[k]))
