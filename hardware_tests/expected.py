#!/usr/bin/env python3
"""Expected replies of hardware_tests/printer_tester/printer_tester.ino, from the firmware run in the emulator.

  python3 expected.py [ROM] [TEST ...] > expected.txt      (a few minutes; all tests when none is given)

Each test is the sketch's sequence with the sketch's delays; a byte takes 0.6 ms (the analyser measures
8 bits of 80.7 us, 0.65 ms). Poll times are counted as polls x 100 ms (the real poll period is about 112 ms). Test 14 (reply timing) has no expectation here: the emulator's exchange is instantaneous.
"""
import copy, os, sys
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
for test in sys.argv[2:] or [str(k) for k in range(1, 14)] + ['15', '16', '18', '19', '20', '21', '22', '23', '24', '25']:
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
        # SRAM order -> data order: where each byte of a slot is stored (two packets of known bytes on a copy)
        def stored(data):
            q = copy.deepcopy(p); Lq = Link(q, byte_us=BYTE_MS * 1000); Lq.packet(1); q.run_ms(100); Lq.packet(4, bytes(data)); q.run_ms(100)
            return q
        q1 = stored([i & 255 for i in range(640)]); q2 = stored([i >> 8 for i in range(640)])
        addr = {q1.sram[a] | q2.sram[a] << 8: a for a in range(640)}
        for wait in (5, 20, 100):
            prep()
            for k in range(0x1680):
                p.sram[k] = 0x11                     # mark the memory, to see what the packets left untouched
            pkt(4, bytes([0xFE, 0xFF] * 5), comp=1, label='DATA compressed black (10 bytes)'); p.run_ms(wait)
            pkt(4, LIGHT, label='DATA light grey, %d ms later' % wait)
            pkt(4, label='EMPTY'); pkt(2, PRINT, label='PRINT'); poll_until_idle('then')
            b1 = [p.sram[addr[i]] for i in range(640)]; b2 = [p.sram[640 + addr[i]] for i in range(640)]
            n1 = next((i for i, b in enumerate(b1) if b != 0xFF), 640)
            n2 = sum(1 for i in range(640) if b2[i] != 0x11)
            out.append('band 1: %d of 640 bytes black, then %s; band 2: %d bytes of the light grey packet, %d left from before' % (
                n1, ('bytes ' + ','.join(sorted({'%02X' % x for x in b1[n1:]}))) if n1 < 640 else 'nothing else', n2, 640 - n2))
            p.run_ms(1000)
    elif test == '16':
        for sil in range(110, 141):
            prep(); pkt(4); pkt(0x0F); p.run_ms(sil - 5)
            pkt(0x0F, label='INQ after %d ms of silence' % sil)
    elif test == '18':
        prep(); pkt(4, LIGHT); pkt(4); pkt(2, PRINT, label='PRINT'); pkt(1, label='INIT right after PRINT'); poll_until_idle('then')
        prep(); pkt(4, LIGHT); pkt(4); pkt(2, PRINT, label='PRINT'); p.run_ms(40 - 5); pkt(1, label='INIT 40 ms after PRINT'); poll_until_idle('then')
    elif test in ('19', '20'):
        band = bytes(((((t % 20) // 5) >> (b & 1)) & 1) * 0xFF for t in range(40) for b in range(16))
        jobs = [(0xE4, 0x40), (0x00, 0x40), (0x1B, 0x40)] if test == '19' else [(0xE4, 0x00), (0xE4, 0x40), (0xE4, 0x7F), (0xE4, 0x80)]
        for pal, ex in jobs:
            prep(); pkt(4, band, label='DATA 4 grey levels'); pkt(4, label='EMPTY'); pkt(2, bytes([1, 0x13, pal, ex]), label='PRINT palette %02X exposure %02X' % (pal, ex)); poll_until_idle('then')
    elif test == '21':
        prep(); pkt(4, label='EMPTY'); pkt(4, label='second EMPTY'); pkt(0x0F, label='INQ')
        prep(); pkt(4, LIGHT, comp=2, label='DATA compression 2'); pkt(0x0F, label='INQ')
        prep(); pkt(4, label='EMPTY'); pkt(4, LIGHT, label='DATA after EMPTY'); pkt(0x0F, label='INQ')
        prep(); pkt(4, LIGHT); pkt(4); pkt(2, bytes([1, 0x13, 0xE4]), label='PRINT with 3 arguments'); pkt(0x0F, label='INQ')
        prep(); pkt(4, bytes(0x400), comp=1, label='DATA compressed, length 0x400'); pkt(0x0F, label='INQ')
        prep()
    elif test == '22':
        prep(); pkt(8, label='BREAK while idle'); pkt(4, LIGHT, label='DATA'); pkt(0x0F, label='INQ'); pkt(1, label='INIT'); pkt(4, LIGHT, label='DATA'); pkt(0x0F, label='INQ')
        prep()
        for _ in range(3):
            pkt(4, LIGHT)
        pkt(4); pkt(2, PRINT, label='PRINT 3 bands'); p.run_ms(1000); pkt(8, label='BREAK'); p.run_ms(3000)
        pkt(4, BLACK, label='DATA black, no INIT'); pkt(4, label='EMPTY'); pkt(2, PRINT, label='PRINT'); poll_until_idle('then')
    elif test == '23':
        prep(); pkt(4, LIGHT); pkt(4); pkt(2, PRINT, label='PRINT'); poll_until_idle('job 1')
        pkt(4, BLACK, label='DATA black, no INIT'); pkt(4, label='EMPTY'); pkt(2, PRINT, label='PRINT'); poll_until_idle('job 2')
    elif test == '24':
        prep(); pkt(4, LIGHT); pkt(4); pkt(2, bytes([2, 0x00, 0xE4, 0x40]), label='PRINT 2 copies, no margins'); poll_until_idle('then')
        prep(); pkt(4); pkt(2, bytes([0, 0x03, 0xE4, 0x40]), label='PRINT 0 sheets, margin 3 (feed only)'); poll_until_idle('then')
        prep(); pkt(4, LIGHT); pkt(4); pkt(2, PRINT, label='PRINT'); p.run_ms(500); pkt(2, PRINT, label='PRINT again while printing'); poll_until_idle('then')
    elif test == '25':
        NOMARGIN = bytes([1, 0x00, 0xE4, 0x40])
        prep()
        for _ in range(3):
            pkt(4, LIGHT)
        pkt(4); pkt(2, NOMARGIN, label='PRINT 3 bands, no margins'); p.run_ms(1500); pkt(8, label='BREAK 1.5 s later (printing a band)')
        pkt(4, BLACK, label='DATA right after'); pkt(0x0F, label='INQ')
        for _ in range(30):
            p.run_ms(100); pkt(0x0F)
        pkt(0x0F, label='INQ after 3 s of polls'); pkt(4, BLACK, label='DATA'); pkt(0x0F, label='INQ')
        p.run_ms(300); pkt(4, BLACK, label='DATA after 300 ms of silence'); pkt(0x0F, label='INQ')
        pkt(1, label='INIT'); pkt(4, BLACK, label='DATA'); pkt(4, label='EMPTY'); pkt(2, NOMARGIN, label='PRINT'); poll_until_idle('then')
    p.run_ms(300)
    print('\n'.join(out)); sys.stdout.flush(); out.clear()
