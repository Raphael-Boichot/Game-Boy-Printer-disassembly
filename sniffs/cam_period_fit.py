"""Fit the cam revolution (encoder pulses per turn) to the busy polls of real Game Boy Camera prints.

usage: python3 sniffs/cam_period_fit.py OUT.json PERIOD [PERIOD ...]

For each cam period, a fresh emulated printer prints each Camera job of the captures (bands, margins) and the
busy time is measured. The Camera polls every 100.5 ms while printing (the owner's real-time capture of a Game Boy
Camera, Printer_protocol.md sections 9 and 16; camera disassembly docs 17.11: 89.1 ms of silence between two INQUIRY
packets plus the 11.35 ms packet), so the real busy time is about polls x 100.5 ms.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'emulator'))
from gbprinter_emu import Printer, Link, MC_PER_S
rev8 = lambda v: int('{:08b}'.format(v)[::-1], 2)
JOBS = [('Game Boy Camera', 9, 0x13, 140), ('Game Boy Camera 2', 3, 0x10, 43), ('Game Boy Camera 2', 7, 0x00, 75),
        ('Game Boy Camera 2', 5, 0x03, 86), ('Hello Kitty Pocket Camera', 9, 0x10, 109), ('Hello Kitty Pocket Camera', 1, 0x03, 44)]
rom = open(os.path.join(HERE, '..', 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()
out = {}
for period in (int(a) for a in sys.argv[2:]):
    res = []
    for name, bands, margins, polls in JOBS:
        p = Printer(rom); p.cam_period = period; p.run_ms(5000)
        L = Link(p, byte_us=1000)
        L.packet(0x01)
        for i in range(bands): L.packet(0x04, bytes([0x55]) * 640)
        L.packet(0x04); L.packet(0x02, bytes([1, margins, 0xE4, 0x40]))
        t0 = p.cyc; seen = False
        while (p.cyc - t0) * 1000.0 / MC_PER_S < 60000:
            p.run_ms(2)
            b = rev8(p.m[0x7C]) & 0x02
            if b: seen = True
            elif seen: break
        res.append(round((p.cyc - t0) * 1000.0 / MC_PER_S))
    out[period] = res
    print(period, res, flush=True)
    json.dump(out, open(sys.argv[1], 'w'))
