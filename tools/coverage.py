#!/usr/bin/env python3
"""Measure which code bytes of the ROM the emulator runs, and check that it runs nothing outside the traced code.

  python3 tools/coverage.py OUT.md [SCENARIO ...]

The code is every instruction line of the listing (TMP87C840_printer_rom.asm; db / dw lines are data). The emulator
(emulator/gbprinter_emu.py) records every instruction it starts while it runs the scenarios: the repository's own
emulator runs (emulator/claims.py, pandocs_check.py, strobe_check.py, hardware_tests/expected.py), the self-test
banner (front button held at power-on), and 'forced': runs that force the inputs a working printer rarely gives (the
front button while idle or homing, a low or falling battery, a temperature that changes between the periodic reading
and the job start, a stuck or misread cam sensor, a Print packet with extra bytes, short and split compressed packets, an Init posted as busy is set (RAM forced),
an all-black picture with a cold head at the highest exposure, two copies). By default all of them. A byte counts as run when the instruction it belongs
to was started at least once. OUT.md lists the totals and every block of code that never ran, with its routine.
"""
import io, os, re, runpy, sys, contextlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'emulator'))
import gbprinter_emu

ALL = ['emulator/claims.py', 'emulator/pandocs_check.py', 'emulator/strobe_check.py', 'hardware_tests/expected.py', 'selftest', 'forced']
if len(sys.argv) < 2:
    sys.exit(__doc__)
out, scen = sys.argv[1], sys.argv[2:] or ALL

code, label, names = {}, {}, {}
cur = None
for line in open(os.path.join(ROOT, 'TMP87C840_printer_rom.asm')):
    m = re.match(r'^([A-Za-z_]\w*):', line)
    if m:
        cur = m.group(1)
    m = re.match(r'^  ([0-9A-F]{4})  ([0-9a-f]+)\s+(\S+)', line)
    if m and m.group(3) not in ('db', 'dw', 'ds'):
        a = int(m.group(1), 16); code[a] = len(m.group(2)) // 2; label[a] = cur

hits = set()
G = gbprinter_emu
G.Printer._hook = None; G.Printer._camforce = None
orig_step, orig_cam = G.Printer.step, G.Printer.cam_level
def step(self):            # recorded here, not in pc_hits, which the scripts' deep copies of a printer would not share
    if self._hook:
        self._hook(self)
    hits.add(self.pc); return orig_step(self)
def cam_level(self):
    return self._camforce if self._camforce is not None else orig_cam(self)
G.Printer.step = step; G.Printer.cam_level = cam_level


def forced(rom):
    """Runs that force the inputs (see the docstring); each starts from a fresh power-on."""
    img = bytes(range(256)) * 2 + bytes(128); black = bytes([0xFF]) * 640

    def boot(**k):
        p = G.Printer(rom, **k); p.run_ms(2000); return p, G.Link(p)

    def job(L, data=(img,), args=(1, 0x00, 0xE4, 0x40), comp=0):
        L.packet(0x01)
        for d in data:
            L.packet(0x04, d, compress=comp)
        L.packet(0x04); L.packet(0x02, bytes(args))

    def poll(p, L, ms):
        for _ in range(ms // 100):
            p.run_ms(100); L.packet(0x0F)

    def at(addr, action):        # run action(p) each time the instruction at addr is about to run
        def h(p):
            p._camforce = None
            if p.pc == addr:
                action(p)
        return h

    def invert_cam(addr):        # the cam sensor reads the opposite of its state, once, at addr
        done = []
        def h(p):
            p._camforce = None
            if p.pc == addr and not done:
                done.append(1); p._camforce = 1 - orig_cam(p)
        return h

    p, L = boot(); p.button = True; p.run_ms(3000); p.button = False; poll(p, L, 4000)                 # button feed while idle
    p = G.Printer(rom); p.run_ms(700); p.button = True; p.run_ms(3000); p.button = False; p.run_ms(3000)  # button during the homing
    p, L = boot(); p.button = True; p.run_ms(3000); L.packet(0x0F); L.packet(0x01); p.button = False; poll(p, L, 4000)
    p, L = boot(); job(L); p.run_ms(500); p.button = True; p.run_ms(400); p.button = False; poll(p, L, 6000)
    p, L = boot(); job(L); p.run_ms(800); p.batt_adc = 0x70; poll(p, L, 6000)                          # battery low during a job
    p, L = boot(); p.button = True; p.run_ms(1500); p.batt_adc = 0x70; p.run_ms(1500); p.button = False; poll(p, L, 4000)
    p, L = boot(batt_adc=0x96); job(L); p.run_ms(800); p.batt_adc = 0x8A; poll(p, L, 6000)             # battery falling by 12
    p, L = boot(); p._hook = at(0xAACF, lambda q: setattr(q, 'batt_adc', 0x70)); job(L); poll(p, L, 6000)
    p, L = boot()                                                                                      # temperature bad only at the job start
    p._hook = at(0x8700, lambda q: setattr(q, 'temp_adc', 0x20)); job(L); poll(p, L, 2000)
    p, L = boot(); p.cam_high = 400; job(L, args=(1, 0x13, 0xE4, 0x40)); poll(p, L, 15000)             # cam sensor stuck high
    p, L = boot(); job(L); p.run_ms(2500); p.jam = True; poll(p, L, 8000)                              # jam late in a band
    p, L = boot(); job(L, args=(1, 0, 0xE4, 0x40, 0x12, 0x34)); poll(p, L, 6000)                       # Print with 6 bytes
    p, L = boot(); job(L, data=(bytes([0x81, 0xAA]) * 20 + bytes([0x03, 1, 2, 3, 4]),), comp=1); poll(p, L, 6000)   # short compressed packet
    p, L = boot(); job(L, data=(bytes([0x80]), bytes([0xAA]), bytes([0x3F]) + bytes(64)), comp=1); poll(p, L, 6000) # a repeat split over packets
    p, L = boot(temp_adc=0xD6); job(L, data=(black,) * 9, args=(1, 0, 0xFF, 0x7F)); poll(p, L, 14000)  # black, cold head, top exposure
    p, L = boot(); job(L, args=(2, 0x11, 0xE4, 0x40)); poll(p, L, 14000)                               # two copies
    for a in (0xB152, 0xB19D, 0xB1E6, 0xB302):                                                         # cam misread in a job / a feed
        p, L = boot(); p._hook = invert_cam(a); job(L, args=(1, 0x11, 0xE4, 0x40)); poll(p, L, 8000)
        p, L = boot(); p._hook = invert_cam(a); p.button = True; p.run_ms(2500); p.button = False; poll(p, L, 3000)
    def busy_at_post(q):         # busy set as the Init is posted (B6E1): the deferred Init, run at the end of the next job
        if not getattr(q, '_forced', 0):
            q.m[0x7C] |= 0x40; q._forced = 1
    p, L = boot(); L.packet(0x01); L.packet(0x04, img); L.packet(0x04)
    p._hook = at(0xB6E1, busy_at_post); L.packet(0x01); p.run_ms(20); p._hook = None; p.m[0x7C] &= ~0x40; p.run_ms(10)
    L.packet(0x02, bytes([1, 0, 0xE4, 0x40])); poll(p, L, 7000)
    for a in (0xB077, 0xB0CA):                                                                         # cam misread in the homing
        p = G.Printer(rom); p._hook = invert_cam(a); p.run_ms(3000)

rom_path = os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin')
for s in scen:
    if s == 'forced':
        forced(open(rom_path, 'rb').read())
    elif s == 'selftest':
        p = gbprinter_emu.Printer(open(rom_path, 'rb').read(), button=True); p.run_ms(3500); p.button = False; p.run_ms(9000)
    else:
        argv, cwd = sys.argv, os.getcwd()
        sys.argv = [s]; os.chdir(os.path.dirname(os.path.join(ROOT, s)))
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                runpy.run_path(os.path.join(ROOT, s), run_name='__main__')
        finally:
            sys.argv = argv; os.chdir(cwd)
    print('%-28s %5d instructions seen so far' % (s, len(hits)), file=sys.stderr)

outside = sorted(a for a in hits if a not in code)
total = sum(code.values()); run = sum(n for a, n in code.items() if a in hits)
blocks = []          # runs of consecutive instructions never started
for a in sorted(code):
    if a in hits:
        continue
    if blocks and blocks[-1][1] == a:
        blocks[-1][1] = a + code[a]; blocks[-1][2] += code[a]
    else:
        blocks.append([a, a + code[a], code[a], label[a]])
L = ['# Code coverage of the emulator runs', '',
     'Generated by `tools/coverage.py` (method in its docstring). Scenarios: %s.' % ', '.join('`%s`' % s for s in scen), '',
     '- Code bytes in the listing: %s; run: %s (%.1f %%); never run: %s in %d blocks.' % ('{:,}'.format(total), '{:,}'.format(run), 100.0 * run / total, '{:,}'.format(total - run), len(blocks)),
     '- Instructions started outside the listing\'s code: %d%s.' % (len(outside), (' (' + ', '.join('%04X' % a for a in outside[:20]) + ')') if outside else ''),
     '', '## Code never run', '', '| Address | Bytes | In routine |', '|---|---|---|']
L += ['| %04X–%04X | %d | %s |' % (a, e - 1, n, lab) for a, e, n, lab in blocks]
open(out, 'w').write('\n'.join(L) + '\n')
print('\n'.join(L[:6]))
