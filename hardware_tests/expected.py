#!/usr/bin/env python3
"""Expected replies of hardware_tests/printer_tester/printer_tester.ino, from the firmware run in the emulator.

  python3 expected.py [ROM] > expected.txt      (a few minutes)

Each test is the sketch's sequence with the sketch's delays; a byte takes 0.6 ms (8 bits of 61 us plus the
Arduino's overhead). Test 14 (reply timing) has no expectation here: the emulator's exchange is instantaneous.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'emulator'))
from gbprinter_emu import Printer, Link

rom = open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()
p = Printer(rom); p.run_ms(3000)
BYTE_MS = 0.6
L = Link(p, byte_us=BYTE_MS * 1000)
LIGHT, BLACK = bytes([0xFF, 0x00] * 320), bytes([0xFF, 0xFF] * 320)
out = []


def pkt(cmd, data=b'', comp=0, bad=False, length=None, pause=None, label=None):
    n = len(data) if length is None else length
    hdr = [cmd, comp, n & 0xFF, n >> 8]
    chk = (sum(hdr) + sum(data)) & 0xFFFF
    if bad:
        chk ^= 0x0101
    body = [0x88, 0x33] + hdr + list(data) + [chk & 0xFF, chk >> 8, 0, 0]
    rx = []
    for i, b in enumerate(body):
        if pause and i == pause[0]:
            p.run_ms(pause[1])
        rx.append(L.xfer(b))
    p.run_ms(5)                                   # the sketch waits 5 ms after every packet
    s = '%02X %02X' % (rx[-2], rx[-1])
    if label:
        out.append('%s -> %s' % (label, s))
    return rx


def raw(bs, label):
    rx = [L.xfer(b) for b in bs]; p.run_ms(5)
    out.append('%s -> printer sent %s' % (label, ' '.join('%02X' % x for x in rx)))


def prep():
    pkt(1); p.run_ms(100)


def poll_until_idle(tag, every=100):
    seen, t = [], 0
    while True:
        p.run_ms(every); t += every
        s = pkt(0x0F)[-1]
        if not seen or seen[-1][0] != s:
            seen.append((s, t))
        if not s & 0x02 and t > 300 or t > 60000:
            break
    out.append('%s polls every %d ms: %s' % (tag, every, ', '.join('%02X from %d ms' % x for x in seen)))


PRINT = bytes([1, 0x13, 0xE4, 0x40])
for test in sys.argv[2:] or [str(k) for k in range(1, 14)] + ['15']:
    out.append('== test %s' % test)
    if test == '1':
        prep(); pkt(0x0F, bad=True, label='INQ bad checksum'); pkt(0x0F, label='INQ'); pkt(0x0F, label='INQ')
    elif test == '2':
        prep(); pkt(4, BLACK, bad=True, label='DATA black, bad checksum'); pkt(4, LIGHT, label='DATA light grey')
        pkt(4, label='EMPTY'); pkt(2, PRINT, label='PRINT'); poll_until_idle('then')
    elif test == '3':
        prep(); pkt(4, LIGHT, label='DATA light grey'); pkt(4, label='EMPTY'); pkt(2, PRINT, bad=True, label='PRINT bad checksum')
        for _ in range(10):
            p.run_ms(100); pkt(0x0F)
        pkt(0x0F, label='INQ after 1.1 s'); pkt(2, PRINT, label='PRINT'); poll_until_idle('then')
        pkt(0x0F, label='INQ'); pkt(1, label='INIT'); pkt(0x0F, label='INQ')
    elif test == '4':
        prep(); pkt(4, LIGHT, label='DATA'); pkt(0x0F, label='INQ'); pkt(0x0F, label='INQ'); pkt(4, LIGHT, label='DATA')
        pkt(4, label='EMPTY'); pkt(0x0F, label='INQ')
    elif test == '5':
        prep(); pkt(4, LIGHT, label='DATA'); pkt(2, PRINT, label='PRINT (no EMPTY before)'); p.run_ms(200); pkt(0x0F, label='INQ 200 ms later')
        p.run_ms(1000); pkt(0x0F, label='INQ 1.2 s later')
    elif test == '6':
        prep(); pkt(4, bytes(0x3FF), label='DATA length 0x3FF'); pkt(0x0F, label='INQ')
        prep(); pkt(4, bytes(0x400), label='DATA length 0x400'); pkt(0x0F, label='INQ')
    elif test == '7':
        prep()
        for k in range(9):
            pkt(4, LIGHT, label='DATA %d light grey' % (k + 1))
        pkt(4, BLACK, label='DATA 10 black'); pkt(4, label='EMPTY'); pkt(2, PRINT, label='PRINT'); poll_until_idle('then')
    elif test == '8':
        prep(); pkt(4, bytes([0xFE, 0xFF] * 5), comp=1, label='DATA compressed black (10 bytes)'); pkt(4, LIGHT, label='DATA light grey')
        pkt(4, label='EMPTY'); pkt(2, PRINT, label='PRINT'); poll_until_idle('then')
    elif test == '9':
        prep(); pkt(4, LIGHT); pkt(4); pkt(2, PRINT); poll_until_idle('job')
        pkt(0x0F, label='INQ after the job'); raw([0] * 16, '16 x 00'); p.run_ms(20); pkt(0x0F, label='INQ')
    elif test == '10':
        prep(); pkt(4, LIGHT); pkt(4); pkt(2, PRINT, label='PRINT'); p.run_ms(200); raw([0] * 16, '16 x 00 while printing')
        poll_until_idle('then', every=50)
    elif test == '11':
        prep()
        for _ in range(9):
            pkt(4, LIGHT)
        pkt(4); pkt(2, PRINT, label='PRINT 9 bands'); p.run_ms(1000); pkt(8, label='BREAK 1 s later')
        for k in range(3):
            p.run_ms(100); pkt(0x0F, label='INQ')
        p.run_ms(3000); pkt(0x0F, label='INQ 3 s later'); pkt(4, LIGHT, label='DATA'); pkt(0x0F, label='INQ')
        pkt(1, label='INIT'); pkt(0x0F, label='INQ'); pkt(4, LIGHT, label='DATA'); pkt(0x0F, label='INQ')
    elif test == '12':
        prep(); pkt(3, label='command 0x03'); pkt(0x0F, label='INQ')
        pkt(4, LIGHT, label='DATA'); pkt(0x7F, label='command 0x7F'); pkt(0x0F, label='INQ')
    elif test == '13':
        prep(); pkt(0x0F, pause=(3, 4), label='INQ, 4 ms pause after byte 3'); pkt(0x0F, label='INQ')
        pkt(0x0F, pause=(3, 7), label='INQ, 7 ms pause after byte 3'); pkt(0x0F, label='INQ')
    elif test == '15':
        for wait in (5, 20, 100):
            prep(); pkt(4, bytes([0xFE, 0xFF] * 5), comp=1, label='DATA compressed black (10 bytes)'); p.run_ms(wait)
            pkt(4, LIGHT, label='DATA light grey, %d ms later' % wait)
            s0 = bytes(p.sram[:640]); black = next((i for i, b in enumerate(s0) if b != 0xFF), 640)
            pkt(4, label='EMPTY'); pkt(2, PRINT, label='PRINT'); poll_until_idle('then')
            out.append('first band: %d of its 640 bytes black (%s)' % (black, 'whole' if black == 640 else 'cut short'))
            p.run_ms(1000)
    p.run_ms(300)
    print('\n'.join(out)); sys.stdout.flush(); out.clear()
