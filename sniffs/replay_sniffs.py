"""Replay real Game Boy <-> printer captures through the firmware emulator and compare the replies.

usage: python3 sniffs/replay_sniffs.py CAPTURE.txt OUT.json [gap_ms] [byte_us]

Every Game Boy byte is clocked into the emulated printer (1 ms per byte, like the Game Boy Camera,
which takes 0.98 ms per byte); packets are gap_ms apart (default 90 ms, about the Camera's silence between two status polls: 89.1 ms measured).
The captures have no timestamps, so the time of the busy polls is rebuilt: at each accepted PRINT a
copy of the emulator runs the job to its end, and the busy packets of the capture are spread over that
time; at the first real reply that is no longer busy the emulator runs on until its own job ends
(sniffs/README.md). Every other status bit is the firmware's answer. Result: one row per packet (real and emulated reply), the
busy-wait time per print, and the packets where the two differ.
"""
import copy, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'emulator'))
sys.path.insert(0, HERE)
from gbprinter_emu import Printer, Link, MC_PER_S
from parse_sniffs import parse, fields

rev8 = lambda v: int('{:08b}'.format(v)[::-1], 2)
GLITCH = ([0x40, 0x83],)      # 81 06 shifted by one bit: a sniffer artefact (one clock edge lost)

def main(cap, out, gap_ms=90, byte_us=1000):
    rom = open(os.path.join(HERE, '..', 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()
    p = Printer(rom); p.run_ms(3000)
    L = Link(p, byte_us=byte_us)
    bms = byte_us / 1000.0                             # link time of one byte, ms
    meta, pk = parse(cap)
    rows = []; prints = []
    ms = lambda: p.cyc * 1000.0 / MC_PER_S
    st = lambda: rev8(p.m[0x7C])                       # internal status register, in protocol bit order
    ok = lambda r: r[0] == 0x81                        # a reply the sniffer read correctly
    sched = []                                         # gaps to use for the busy polls of the current print
    t_last = ms()                                      # time of the last byte on the link
    for i, (lab, b) in enumerate(pk):
        x = fields(b); real = b[-2:]
        silence = 0.0; wait = 0.0
        # the real printer had finished its job: a game that waits instead of polling; let the emulator finish too
        if ((ok(real) and not real[1] & 0x02) or real == [0xFF, 0xFF]) and st() & 0x02:
            t0 = ms()
            while st() & 0x02 and ms() - t0 < 60000:
                p.run_ms(2)
            wait = ms() - t0
        # the real printer dropped "image data full" with no Init: give the emulator the silence it needs
        # (not for DATA / PRINT; for INIT / BREAK not while the firmware masks 0x04 in its replies, flag 0x71 bit 1;
        # a status poll shows 0x04 even then)
        if (ok(real) and not real[1] & 0x06 and st() & 0x04 and not st() & 0x02
                and x['cmd'] not in (0x02, 0x04) and (x['cmd'] == 0x0F or not p.m[0x71] & 0x02)):
            t0 = ms()
            while st() & 0x04 and ms() - t0 < 1000:
                p.run_ms(1)
            silence = ms() - t_last                    # whole silence since the last byte
        gb = b[:-2] + [0x00, 0x00]
        rx = [L.xfer(v) for v in gb]
        emu = rx[-2:]
        t_last = ms()
        rows.append(dict(i=i, label=lab, cmd=x['cmd'], comp=x['comp'], n=x['n'],
                         args=x['payload'][:4] if x['cmd'] != 4 else [], real=real, emu=emu,
                         silence_ms=round(silence, 1), wait_ms=round(wait, 1), same=(real == emu)))
        if x['cmd'] == 0x02 and emu[0] == 0x81 and len(x['payload']) >= 4:
            # busy length of this job in the firmware: run a copy to the end
            q = copy.deepcopy(p); t0 = q.cyc; end = None
            while (q.cyc - t0) * 1000.0 / MC_PER_S < 120000:
                q.run_ms(2)
                if (q.cyc - t0) * 1000.0 / MC_PER_S > 40 and not rev8(q.m[0x7C]) & 0x02:
                    end = (q.cyc - t0) * 1000.0 / MC_PER_S; break
            # the real replies after PRINT: k0 packets before busy shows (busy comes 26 ms after PRINT), then n_busy busy ones
            k0 = n_busy = 0; busy_len = []
            for lab2, b2 in pk[i + 1:]:
                r2 = b2[-2:]
                if r2 in GLITCH:                       # a printer serial-output error (40 83) inside the busy phase counts as busy
                    if n_busy:
                        n_busy += 1; busy_len.append(len(b2))
                    continue
                if not ok(r2):                         # FF FF: the printer abandoned the packet; the job is over
                    break
                if r2[1] & 0x02:
                    n_busy += 1; busy_len.append(len(b2))
                elif n_busy:
                    break
                elif r2[1] & 0x04 and k0 < 3:
                    k0 += 1
                else:
                    break
            period = gap = None
            if end and n_busy:
                # the busy packets take their own length on the link; the rest of the job is spread as equal gaps
                t_free = end - (10 * bms + 1) * k0 - bms * sum(busy_len)
                gap = t_free / (n_busy + 1.5)          # a little short: the emulator is still busy at every real busy
                                                       # reply, and finishes its job just before the first idle one
                period = (end - (10 * bms + 1) * k0) / (n_busy + 0.5)
                sched = [1.0] * k0 + [max(gap, 0.5)] * (n_busy + 1)
            prints.append(dict(packet=i, args=x['payload'][:4], busy_ms=end, early_polls=k0, busy_polls=n_busy,
                               poll_period_ms=round(period, 1) if period else None,
                               gap_ms=round(gap, 1) if gap else None))
        p.run_ms(sched.pop(0) if sched else gap_ms)
    json.dump(dict(capture=os.path.basename(cap), meta=meta, gap_ms=gap_ms, byte_us=byte_us, rows=rows, prints=prints), open(out, 'w'))
    diff = [r for r in rows if not r['same']]
    print('%s: %d packets, %d differ, %d prints' % (os.path.basename(cap), len(rows), len(diff), len(prints)))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 90,
         int(sys.argv[4]) if len(sys.argv) > 4 else 1000)
