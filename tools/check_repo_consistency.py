"""Consistency check of the repository: every number the docs quote against the file it comes from,
generated files against a fresh run, links, symbol files, builds.

usage: python3 tools/check_repo_consistency.py [--slow]
  --slow also re-runs the emulator checks (claims.py, strobe_check.py, pandocs_check.py, relocation_test.py, hardware_tests/expected.py; ~25 min)
Prints one line per check (ok / FAIL) and exits with the number of failures.
"""
import csv, hashlib, io, os, re, subprocess, sys, contextlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
ROM_MD5 = 'aa393ec87ccb4220200255ab5adf8ac9'
SLOW = '--slow' in sys.argv
fails = []


def res(name, ok, detail=''):
    print('%-5s %-14s %s' % ('ok' if ok else 'FAIL', name, detail))
    if not ok:
        fails.append(name)


def rd(p):
    return open(os.path.join(ROOT, p), encoding='utf-8').read()


def run(args, cwd=ROOT):
    return subprocess.run([sys.executable] + args, cwd=cwd, capture_output=True, text=True)


# ---------------------------------------------------------------- ROM
rom = open(os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), 'rb').read()
res('rom', hashlib.md5(rom).hexdigest() == ROM_MD5 and len(rom) == 0x8000, 'md5 %s, %d bytes' % (hashlib.md5(rom).hexdigest(), len(rom)))
for f in ('README.md', 'Printer_protocol.md', 'src/README.md', 'symbols/README.md', 'Makefile'):
        txt = rd(f)
        bad = [x for x in re.findall(r'\b[0-9a-f]{32}\b', txt) if x != ROM_MD5]
        res('md5-quoted', not bad, '%s: %s' % (f, 'all md5 quotes are the ROM md5' if not bad else bad))

# ---------------------------------------------------------------- symbol files
def rows(n):
    return list(csv.DictReader(open(os.path.join(ROOT, 'symbols', n))))


names, ram, bits, sfr, types = rows('rom_names.csv'), rows('ram.csv'), rows('ram_bits.csv'), rows('sfr.csv'), rows('rom_types.csv')
tags = [r['tag'] for r in names + ram + bits]
res('tags', set(tags) <= {'C', 'I', '?'}, 'tags used: %s' % sorted(set(tags)))
nC, nI, nQ = tags.count('C'), tags.count('I'), tags.count('?')
allnames = [r['name'] for r in names + ram + sfr]
res('names-unique', len(allnames) == len(set(allnames)), '%d names' % len(allnames))
res('names-ident', all(re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', n) for n in allnames), 'identifier syntax')
nmap = {r['addr']: r for r in names}
bad = []
for r in types:                         # a typed block that has a name: same name in the note (if any), same tag
    n = nmap.get(r['start'])
    if n:
        first = (r['note'] or '').split(' ')[0]
        if (first.startswith(('Tab_', 'Gfx_')) and first != n['name']) or r['tag'] != n['tag']:
            bad.append('%s %s/%s vs %s/%s' % (r['start'], first or '-', r['tag'], n['name'], n['tag']))
res('types-names', not bad, 'rom_types.csv agrees with rom_names.csv' if not bad else bad[:5])

import tempfile, shutil, filecmp
TMPD = tempfile.mkdtemp()                # every scratch file of the checker goes here (portable, never stale)

# ---------------------------------------------------------------- listing is fresh (build also reassembles it)
lst_path = os.path.join(ROOT, 'TMP87C840_printer_rom.asm')
committed = open(lst_path).read()
out = run(['tools/build_listing.py', os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), os.path.join(TMPD, '_fresh_listing.asm')])
fresh = open(os.path.join(TMPD, '_fresh_listing.asm')).read() if out.returncode == 0 else ''
res('listing-build', out.returncode == 0 and 'reassembled from the instruction text: md5 ' + ROM_MD5 in out.stdout, out.stdout.strip().splitlines()[-1] if out.stdout else out.stderr[-200:])
res('listing-fresh', fresh == committed, 'committed listing equals a fresh build' if fresh == committed else 'listing is stale: run make listing')
stats = out.stdout
m = re.search(r'bytes by type: (.*) \(total', stats)
bt = dict((k, int(v)) for k, v in re.findall(r'(\w+) (\d+)', m.group(1))) if m else {}
m = re.search(r'automatic labels left: (\d+)', stats)
auto = int(m.group(1)) if m else -1

# ---------------------------------------------------------------- src builds, is fresh
out = run(['tools/t870asm.py', 'src/main.asm', os.path.join(TMPD, '_src.bin')])
srcmd5 = hashlib.md5(open(os.path.join(TMPD, '_src.bin'), 'rb').read()).hexdigest() if out.returncode == 0 else '-'
res('src-build', srcmd5 == ROM_MD5, 'src/main.asm -> md5 %s' % srcmd5)
tmp = tempfile.mkdtemp()
shutil.copytree(ROOT, os.path.join(tmp, 'r'), ignore=shutil.ignore_patterns('.git', 'build', '__pycache__', 'emulator', 'hardware'))
o2 = run(['tools/make_source.py'], cwd=os.path.join(tmp, 'r'))
def tree(top):                          # relative paths of every file under top, hand-written README excluded
    return {os.path.relpath(os.path.join(dp, f), top) for dp, dn, fn in os.walk(top) for f in fn} - {'README.md'}
mine, gen = tree(os.path.join(ROOT, 'src')), tree(os.path.join(tmp, 'r', 'src'))
diffs = sorted('only committed: ' + f for f in mine - gen) + sorted('only generated: ' + f for f in gen - mine)
diffs += sorted('differs: ' + f for f in mine & gen
                if not filecmp.cmp(os.path.join(ROOT, 'src', f), os.path.join(tmp, 'r', 'src', f), shallow=False))
same = not diffs
res('src-fresh', same, 'src/ equals tools/make_source.py output (%d files, both ways)' % len(mine) if same else diffs[:5])
modules = re.findall(r'^include "(\w+\.asm)"', rd('src/main.asm'), re.M)
incfiles = re.findall(r'^include "(\w+\.inc)"', rd('src/main.asm'), re.M)
datafiles = sorted(os.listdir(os.path.join(ROOT, 'src', 'data')))
shutil.rmtree(tmp)

# ---------------------------------------------------------------- numbers quoted in the docs
readme = rd('README.md')
proto = rd('Printer_protocol.md')
symre = rd('symbols/README.md')


def need(name, text, pattern, expected):
    mm = re.search(pattern, text)
    got = mm.groups() if mm else None
    res(name, got == tuple(str(x) for x in expected), 'pattern %r: doc %s, actual %s' % (pattern[:50], got, expected))


fmt = lambda n: '{:,}'.format(n)
need('L1-bytes', readme, r'code ([\d,]+) B, jump tables ([\d,]+) B, tables ([\d,]+) B \(([\d,]+) B byte tables \+ ([\d,]+) B word tables\), fill ([\d,]+) B',
     (fmt(bt.get('code', 0)), fmt(bt.get('jumptable', 0)), fmt(bt.get('bytes', 0) + bt.get('words', 0)), fmt(bt.get('bytes', 0)), fmt(bt.get('words', 0)), fmt(bt.get('fill', 0))))
need('L3-names', readme, r'(\d+) ROM names, (\d+) RAM variables, (\d+) flag bits, (\d+) registers: (\d+) tagged C, (\d+) I, (\d+) \?; (\d+) short branch',
     (len(names), len(ram), len(bits), len(sfr), nC, nI, nQ, auto))
need('L6-inferred', readme, r'(\d+) inferred names left', (nI + nQ,))
need('L5-tree', readme, r'\(([\d]+) modules, (\d+) include files, (\d+) binary tables\)', (len(modules), len(incfiles), len(datafiles)))
need('doubt-list', symre, r'## Names not yet tagged C \((\d+)\)', (nI + nQ,))
rows_listed = len(re.findall(r'^\| (ROM|RAM|bit) \|', symre, re.M))
res('doubt-rows', rows_listed == nI + nQ, '%d rows listed, %d names not tagged C' % (rows_listed, nI + nQ))
co = rd('emulator/claims_output.txt')
mm = re.search(r'(\d+) checks, (\d+) match, (\d+) differ', co)
need('claims-count', readme, r'\((\d+) checks, all matching\)', (mm.group(1) if mm else '?',))
need('emu-readme', rd('emulator/README.md'), r'runs (\d+) protocol checks', (mm.group(1) if mm else '?',))
m2 = re.search(r'two jobs, no Init, no pause: motor pulses, bytes printed\s+expected \S+ \S+ observed (\d+)/1280', co)
need('proto-nojob', proto, r'both print \((\d+) motor pulses and 1,280 bytes each\)', (m2.group(1) if m2 else '?',))
res('claims-output', bool(mm) and mm.group(2) == mm.group(1) and mm.group(3) == '0', mm.group(0) if mm else 'no summary line')
need('proto-checks', proto, r'all (\d+) checks give the result shown', (mm.group(1) if mm else '?',))
so = rd('emulator/strobe_output.txt')
sv = {k: re.search(r'temp ADC 40 %s .*?50%% ([\d.]+)' % k, so).group(1) for k in ('black', 'dark ', 'light')}   # the emulator's mid-picture on-times
need('proto-strobe', proto, r'\| Black \| ([\d.]+) ms \| 1\.56 ms \|\n  \| Dark grey \| ([\d.]+) ms \| 1\.20 ms \|', (sv['black'], sv['dark ']))
need('proto-strobe-light', proto, r'\| Light grey \| ([\d.]+)–[\d.]+ ms \| 0\.96 ms \|', (sv['light'],))
need('proto-strobe-14', proto, r'on-time black ([\d.]+), dark ([\d.]+), light ([\d.]+)–[\d.]+ ms in mid-picture', (sv['black'], sv['dark '], sv['light']))
need('emu-readme-strobe', rd('emulator/README.md'), r'black ([\d.]+) vs 1\.56 ms, dark ([\d.]+) vs 1\.20 ms, light ([\d.]+)–[\d.]+ vs 0\.96 ms', (sv['black'], sv['dark '], sv['light']))

njt = committed.count('jp (PC+A)')
need('jumptables', proto, r'the (\d+) `jp \(PC\+A\)` jump tables', (njt,))
used = 0x8000 - bt.get('fill', 0)
need('used-rom', proto, r'of the ([\d.]+) KB used ROM', ('%.1f' % (used / 1000),))
need('code-kb', proto, r'About (\d+) KB of the', (round(bt.get('code', 0) / 1000),))
need('fill-bytes', proto, r'0xE071–0xFFDF \(([\d,]+) bytes', (fmt(bt.get('fill', 0)),))
secs = [int(x) for x in re.findall(r'^## (\d+)\.', proto, re.M)]
res('proto-order', secs == sorted(secs), 'sections of Printer_protocol.md in order: %s' % secs)

# ---------------------------------------------------------------- real captures (sniffs/) and the cam revolution
rr = rd('sniffs/replay_results.md')
mm = re.search(r'Replayed (\d+) captures with a real printer, (\d+) packets: (\d+) replies identical to the firmware in the emulator, (\d+) broken 0x81 \(`40 83`, printer serial-port errors while printing\), (\d+) other', rr)
if mm:
    ncap, npk, nsame, ngl, noth = (int(x) for x in mm.groups())
    need('sniff-same', proto, r'The (\d+) captures with a real printer hold ([\d,]+) packets; replayed through the firmware, ([\d,]+) replies are identical', (ncap, fmt(npk), fmt(nsame)))
    need('sniff-glitch', proto, r'The other (\d+) read `40 83`', (ngl,))
    res('sniff-other', noth == 0, '%d differences other than broken 0x81 replies' % noth)
else:
    res('sniff-summary', False, 'sniffs/replay_results.md has no summary line')
mm = re.search(r'(\d+) cases needed (\d+) to (\d+) ms of silence', rr)
need('sniff-reset', proto, r'in (\d+) places the real printer dropped 0x04 with no Init\. In the firmware only the idle reset does that, after (\d+) to (\d+) ms', mm.groups() if mm else ('?',))
cam = re.search(r'self\.cam_period = (\d+)', rd('emulator/gbprinter_emu.py')).group(1)
need('cam-emu-readme', rd('emulator/README.md'), r'`cam_period` \((\d+)\) encoder pulses', (cam,))
# the emulator's mechanism is the one measured on the owner's printer (hardware_tests/results/mechanism.md)
mech = rd('hardware_tests/results/mechanism.md'); emu_src = rd('emulator/gbprinter_emu.py')
mt = re.search(r'per cam turn \(between two rising edges of the cam sensor, inside a job\): (\d+) \(', mech)
mw = re.search(r"in the cam sensor's high window: (\d+) \(", mech)
me = re.search(r'Encoder period while the motor runs: median ([\d.]+) ms .*?; per job, ([\d.]+) to ([\d.]+) ms', mech)
enc = re.search(r'self\.enc_period_ms = ([\d.]+)', emu_src).group(1); chigh = re.search(r'self\.cam_high = (\d+)', emu_src).group(1)
res('mech-emu', bool(mt and mw and me) and (mt.group(1), mw.group(1), '%.2f' % float(me.group(1))) == (cam, chigh, '%.2f' % float(enc)),
    "emulator cam_period / cam_high / enc_period_ms %s / %s / %s against mechanism.md %s" % (cam, chigh, enc, (mt.group(1), mw.group(1), me.group(1)) if mt and mw and me else '?'))
need('mech-emu-readme', rd('emulator/README.md'), r'an encoder pulse every ([\d.]+) ms \(median; ([\d.]+)–([\d.]+) ms per job', ('%.2f' % float(enc), me.group(2), me.group(3)) if me else ('?',))
need('mech-proto', proto, r'one cam turn is (\d+) encoder pulses, the cam sensor is active for (\d+) of them, an encoder pulse takes ([\d.]+) ms \(median; ([\d.]+)–([\d.]+) ms per job\)',
     (cam, chigh, '%.2f' % float(enc), me.group(2), me.group(3)) if me else ('?',))
mf = re.search(r'A job from rest: the cam sensor falls after (\d+) \(', mech); cpos = re.search(r'self\.cam_pos = (\d+)', emu_src).group(1)
res('mech-emu-rest', bool(mf) and int(cpos) == int(chigh) - int(mf.group(1)),
    'emulator cam_pos %s against cam_high - first fall from rest (%s - %s)' % (cpos, chigh, mf.group(1) if mf else '?'))
need('cam-proto', proto, r'the emulator uses the measured \*\*(\d+) pulses', (cam,))

# ---------------------------------------------------------------- real-time captures (real_datalogs/), section 16
rep = rd('real_datalogs/decoded/report.md')
def both(name, pat_doc, pat_rep):
    m1 = re.search(pat_rep, rep)
    need(name, proto, pat_doc, m1.groups() if m1 else ('no match in report.md',))
both('rt-decoded', r'Decoded (\d+) sessions: ([\d,]+) bytes, ([\d,]+) packets', r'Decoded (\d+) sessions: ([\d,]+) bytes, ([\d,]+) packets')
both('rt-same', r'([\d,]+) of ([\d,]+) bytes identical \(([\d.]+) %\)', r'([\d,]+) of ([\d,]+) bytes identical \(([\d.]+) %\)')
both('rt-packets', r'The (\d+) packets with a difference', r'(\d+) of [\d,]+ packets have a difference')
both('rt-line', r'\((\d+) packets; then (\d+) reception error and the (\d+) packets after it\)', r'- (\d+) with a broken `0x81`.*?\n- (\d+) where .*?and (\d+) after it')
both('rt-end', r'\*\*The end of a job\*\* \((\d+) packets\)', r'- (\d+) at the end of a job')
both('rt-reset', r'\*\*The idle reset by a few milliseconds\*\* \((\d+) packets\)', r'- (\d+) with 0x04 on one side only')
both('rt-first', r'\*\*The first packet of a capture\*\* \((\d+)\)', r'- (\d+) on the first packet of a capture')
mm = re.search(r'- (\d+) other', rep)
res('rt-other', bool(mm) and mm.group(1) == '0', 'differences with no class in report.md: %s' % (mm.group(1) if mm else '?'))
both('rt-gap', r'over every session, is ([\d.]+) ms', r'inside a packet: ([\d.]+) ms')
both('rt-idle', r'up to ([\d.]+) ms between two status polls \((\d+) cases\) and was cleared after every silence from ([\d.]+) ms \((\d+) cases\)',
     r'up to ([\d.]+) ms between two status polls \((\d+) cases\) and was cleared after every silence from ([\d.]+) ms \((\d+) cases\)')
both('rt-busy', r'up to ([\d.]+) ms after the Print packet are not busy, from ([\d.]+) ms', r'up to ([\d.]+) ms after the PRINT packet are not busy \(\d+\), from ([\d.]+) ms')
both('rt-jobs', r'(\d+) of the (\d+) jobs have an end bracketed by two status polls at most 150 ms apart', r'(\d+) of the (\d+) jobs have an end bracketed by two polls at most 150 ms apart')
both('rt-fit', r'fixed delay ([\d.]+) s, revolution ([\d.]+) to ([\d.]+) s depending on the session, residuals (\d+) ms RMS, (\d+) ms at most',
     r'fixed delay ([\d.]+) s, revolution ([\d.]+) to ([\d.]+) s depending on the session, residuals (\d+) ms RMS, (\d+) ms at most')
tab = dict(((a_, b_), (c_, d_, e_)) for a_, b_, c_, d_, e_ in re.findall(r'\| (double|normal) \| (idle|printing) \| ([\d,]+) \| (\d+) \| (\d+) \|', rep))
if len(tab) == 4:
    exp = (tab[('double', 'printing')][2], tab[('double', 'printing')][1], tab[('double', 'printing')][0], tab[('normal', 'printing')][1],
           tab[('normal', 'printing')][0], str(int(tab[('double', 'idle')][1]) + int(tab[('normal', 'idle')][1])),
           fmt(int(tab[('double', 'idle')][0].replace(',', '')) + int(tab[('normal', 'idle')][0].replace(',', ''))))
    need('rt-serial', proto, r'(\d+) broken `0x81` and (\d+) stray bytes in ([\d,]+) packets at double speed while printing; none and (\d+) in ([\d,]+) packets at normal speed while printing; (\d+) stray bytes in ([\d,]+) packets while idle', exp)
else:
    res('rt-serial', False, 'serial-output table not found in report.md')
gr = re.findall(r'\| (\w+) \| ([\d.]+) us \| ([\d,]+) \| (\d+) \|', rep)
if gr:
    sig = re.search(r'(The broken replies read [^.]*\.)', rep)
    need('rt-sig', proto, r'(The broken replies read [^.]*\.)', (sig.group(1) if sig else 'no such sentence in report.md',))
    need('rt-dblidle', proto, r'no broken `0x81` in the (\d+) game packets at double speed while idle', (tab[('double', 'idle')][0] if len(tab) == 4 else '?',))
else:
    res('rt-hamster', False, 'reply-silence table not found in report.md')
# ---------------------------------------------------------------- section 16: reply timing, games and the hardware tester
hw = rd('hardware_tests/results/Printer_tester_1.md')
tp = re.findall(r'\| tester, printing \| (\d+)–(\d*) µs \(median ([\d.]+)\) \| (\d+) \| (\d+) \|', hw)
ti = re.findall(r'\| tester, idle \| (\d+)–(\d*) µs \(median ([\d.]+)\) \| (\d+) \| (\d+) \|', hw)
gm = {n: (m, c.replace(',', ''), b) for n, m, c, b in re.findall(r'\| ([^|]+), printing \| ([\d.]+) µs \(median\) \| ([\d,]+) \| (\d+) \|', hw)}
if tp and ti and gm:
    need('hw-t0', proto, r'\| Arduino tester, no extra silence \| ([\d.]+) µs \| (\d+) \| (\d+) \|', tp[0][2:])
    need('hw-t15', proto, r'\| Arduino tester, 15 µs more \| ([\d.]+) µs \| (\d+) \| (\d+) \|', tp[1][2:])
    need('hw-t30', proto, r'\| Arduino tester, 30 µs more \| ([\d.]+) µs \| (\d+) \| (\d+) \|', tp[2][2:])
    late = tp[3:]
    need('hw-tlate', proto, r'\| Arduino tester, 45 to 90 µs more \| ([\d.]+) µs and later \| (\d+) \| (\d+) \|',
         (late[0][2], str(sum(int(x[3]) for x in late)), str(sum(int(x[4]) for x in late))))
    need('hw-hamster', proto, r'\| Hamster Club \| ([\d.]+) µs \| ([\d,]+) \| (\d+) \|', (gm['Hamster Club'][0], fmt(int(gm['Hamster Club'][1])), gm['Hamster Club'][2]))
    g122 = [v for v in gm.values() if v[0] == '122.1']
    need('hw-122', proto, r'Asteroids \| ([\d.]+) µs \| ([\d,]+) \| (\d+) \|', ('122.1', fmt(sum(int(v[1]) for v in g122)), str(sum(int(v[2]) for v in g122))))
    need('hw-lovehina', proto, r'\| Love Hina Pocket \| ([\d.]+) µs \| ([\d,]+) \| (\d+) \|', (gm['Love hina pocket'][0], fmt(int(gm['Love hina pocket'][1])), gm['Love hina pocket'][2]))
    need('hw-idle', proto, r'While idle no reply broke, even at ([\d.]+) µs \((\d+) tester polls', (ti[0][2], ti[0][3]))
    res('hw-idle0', all(x[4] == '0' for x in ti), 'tester, idle: %s broken' % sum(int(x[4]) for x in ti))
else:
    res('hw-timing', False, 'reply-timing table not found in hardware_tests/results/Printer_tester_1.md')
# ---------------------------------------------------------------- section 3: the first reply bytes of every capture
rb = {r['first_reply_byte']: int(r['packets']) for r in csv.DictReader(open(os.path.join(ROOT, 'real_datalogs', 'decoded', 'reply_bytes.csv')))}
need('reply-81', proto, r'the first reply byte was `81` in ([\d,]+) packets and `FF` in ([\d,]+);', (fmt(rb.get('81', 0)), fmt(rb.get('FF', 0))))
need('reply-bad', proto, r'`C0` \((\d+)\), `01` \((\d+)\) and `40` \((\d+)\) are a `81` read late', (str(rb.get('C0', 0)), str(rb.get('01', 0)), str(rb.get('40', 0))))
need('reply-80', proto, r'and `80` \((\d+)\) is a `FF` read the same way', (str(rb.get('80', 0)),))
res('reply-set', set(rb) <= {'81', 'FF', 'C0', '01', '40', '80'}, 'first reply bytes seen: %s' % ' '.join(sorted(rb)))
# ---------------------------------------------------------------- section 17, Pan Docs against the firmware
s17 = proto[proto.index('## 17. Pan Docs'):] if '## 17. Pan Docs' in proto else ''
for key, label in (('poll after data', 'Real replies to a status poll right after a data packet: '), ('Init', 'Real replies to Init: '),
                   ('empty data after data', 'empty data after data '), ('empty data after a status poll or Init', 'empty data after a status poll or Init '),
                   ('Print after the empty data packet', 'Print after the empty data packet '), ('Print after a status poll', 'Print after a status poll ')):
    mm = re.search(r'^- %s: (.*)\.$' % re.escape(key), rep, re.M)
    res('pd-' + key.split()[0].lower() + str(len(key)), bool(mm) and (label + mm.group(1)) in s17, '%s%s' % (label, mm.group(1) if mm else 'not in report.md'))
po = rd('emulator/pandocs_output.txt')
def pd(name, pat_out, make):
    mm = re.search(pat_out, po)
    exp = make(*mm.groups()) if mm else None
    res(name, bool(exp) and exp in s17, 'expected in section 17: %s' % exp)
pd('pd-detect', r'0\.5 s after power-on: reply (\w\w \w\w)', lambda a: '0.5 s after power-on: `%s`' % a)
pd('pd-init', r'status 81 (\w\w), Init 81 (\w\w), status 81 (\w\w)', lambda a, b, c: 'status `%s`, Init `%s`, then status `%s`' % (a, b, c))
pd('pd-noend', r'no empty data packet: reply 81 (\w\w)', lambda a: 'Print reply `%s`' % a)
pd('pd-zero', r'after a job: status 81 (\w\w), 16 x 0x00 -> printer sent 00 FF, status 81 (\w\w)', lambda a, b: 'status `%s`, sixteen `00`, status `%s`' % (a, b))
pd('pd-zerobusy', r'polls every 50 ms: FF FF from [\d.]+ s, 81 (\w\w) from', lambda a: '`FF FF` to every poll until the job ended, then `%s`' % a)
pd('pd-big', r'0x3FF bytes: reply 81 00, status 81 00, bytes stored (\d+)', lambda a: 'one packet of 0x3FF bytes, %s bytes stored' % fmt(int(a)))
pd('pd-ten', r'ten 640-byte data packets: last reply 81 \w\w, bytes stored (\d+) \(= 9 bands, 160 x 144', lambda a: 'ten 640-byte packets, %s bytes stored' % fmt(int(a)))
ex8 = [tuple(int(x) for x in m) for m in re.findall(r'^8 .*: ([+-]\d+) % / ([+-]\d+) %$', po, re.M)]
if ex8:
    lo = sorted(-a for a, b in ex8); hi = sorted(b for a, b in ex8)
    exp = '%d to %d %% shorter at 0x00 and %d to %d %% longer at 0x7F' % (lo[0], lo[-1], hi[0], hi[-1])
    res('pd-expo', exp in s17, 'expected in section 17: %s' % exp)
else:
    res('pd-expo', False, 'no exposure lines in emulator/pandocs_output.txt')
fitc = list(csv.DictReader(open(os.path.join(ROOT, 'real_datalogs', 'decoded', 'mech_fit.csv'))))
revs = [float(r['revolution_s']) for r in fitc]
need('rt-fit-csv', rep, r'revolution ([\d.]+) to ([\d.]+) s depending', ('%.3f' % min(revs), '%.3f' % max(revs)))
summ = list(csv.DictReader(open(os.path.join(ROOT, 'real_datalogs', 'decoded', 'summary.csv'))))
need('rt-summary', rep, r'Decoded (\d+) sessions: ([\d,]+) bytes', (len(summ), fmt(sum(int(r['bytes']) for r in summ))))
sal = sorted(f for f in os.listdir(os.path.join(ROOT, 'real_datalogs')) if f.endswith('.sal'))
res('rt-files', len(sal) == len(summ) and all(os.path.exists(os.path.join(ROOT, 'real_datalogs', 'decoded', f[:-4] + '_packets.csv')) for f in sal),
    '%d .sal captures, %d decoded sessions' % (len(sal), len(summ)))
if SLOW:                                      # decode the .sal captures again and compare the committed tables
    import filecmp as _fc
    tmpd = tempfile.mkdtemp()
    o = run(['tools/real_datalogs.py', '--out', tmpd])
    o2 = run(['tools/datalog_jobs.py', tmpd, os.path.join(tmpd, 'jobs.csv')])
    o3 = run(['tools/datalog_mech_fit.py', os.path.join(tmpd, 'jobs.csv'), os.path.join(tmpd, 'mech_fit.csv')])
    o4 = run(['tools/datalog_reply_bytes.py', tmpd, os.path.join(tmpd, 'reply_bytes.csv')])
    names = [f for f in os.listdir(os.path.join(ROOT, 'real_datalogs', 'decoded')) if f.endswith('.csv')]
    bad = [f for f in names if not os.path.exists(os.path.join(tmpd, f)) or not _fc.cmp(os.path.join(ROOT, 'real_datalogs', 'decoded', f), os.path.join(tmpd, f), shallow=False)]
    res('rt-fresh', o.returncode == o2.returncode == o3.returncode == o4.returncode == 0 and not bad, 'decoded tables equal a fresh decode' if not bad else 'differ: %s' % bad[:5])
    shutil.rmtree(tmpd)

# ---------------------------------------------------------------- links in markdown files
for md in [f for f in subprocess.run(['git', '-C', ROOT, 'ls-files', '*.md'], capture_output=True, text=True).stdout.split('\n') if f]:   # every tracked markdown file
    txt = rd(md)
    base = os.path.dirname(os.path.join(ROOT, md))
    links = [l for l in re.findall(r'\]\(([^)#]+)\)', txt) if not re.match(r'https?:', l)]
    missing = [l for l in links if not os.path.exists(os.path.join(ROOT, l.lstrip('/')) if l.startswith('/') else os.path.join(base, l))]   # a leading / is the repository root, as on GitHub
    res('links', not missing, '%s: %d local links%s' % (md, len(links), (', missing %s' % missing) if missing else ''))
    files = set(re.findall(r'`((?:tools|emulator|symbols|src|hardware_tests|hardware|sniffs|real_datalogs)/[\w./-]+\.\w+)`', txt))
    if md.count('/'):                                   # a sub-README also names its own files without the folder
        files |= {f for f in re.findall(r'`([\w./-]+\.(?:py|md|txt|csv|ino|sal|json|jpg))`', txt) if '/' not in f or f.split('/')[0] in ('captures', 'results', 'decoded', 'printer_tester')}
    miss2 = [f for f in files if not os.path.exists(os.path.join(ROOT, f)) and not os.path.exists(os.path.join(base, f))]
    res('file-refs', not miss2, '%s: %d file names quoted%s' % (md, len(files), (', missing %s' % miss2) if miss2 else ''))

# ---------------------------------------------------------------- hardware facts quoted vs symbol files
sfr_txt = rd('symbols/sfr.csv')
p0 = re.search(r'00,P0,port 0 \(QFP pins (\d+)-\d+\)', sfr_txt); p1 = re.search(r'01,P1,port 1 \(QFP pins \d+-(\d+)\)', sfr_txt)
need('pins-P0P1', proto, r'\| Ports P0/P1 \| 0x00/0x01 \(QFP pins (\d+)–(\d+)\)', (p0.group(1), p1.group(1)) if p0 and p1 else ('?',))
ma = re.search(r'8708  ea77(..)     cmp C,\$..\n.*\n  870D  ea77(..)     cmp C,\$..\n  8710  d4..       jr LE', committed)   # error if <= lo-1, ok if <= hi
need('adc-range', proto, r'outside (0x[0-9A-F]{2})–(0x[0-9A-F]{2}) → "other error"', ('0x%02X' % (int(ma.group(1), 16) + 1), '0x%02X' % int(ma.group(2), 16)) if ma else ('?',))

# ---------------------------------------------------------------- code coverage quoted from its result
cov = re.search(r'Code bytes in the listing: ([\d,]+); run: ([\d,]+) \(([\d.]+) %\)', rd('emulator/coverage.md'))
need('coverage', rd('README.md'), r'([\d.]+) % of the code bytes \(([\d,]+) of ([\d,]+)\) run', (cov.group(3), cov.group(2), cov.group(1)) if cov else ('?',))
cov0 = re.search(r"Instructions started outside the listing's code: (\d+)", rd('emulator/coverage.md'))
res('coverage-outside', bool(cov0) and cov0.group(1) == '0', 'no instruction runs outside the listing code' if cov0 and cov0.group(1) == '0' else 'coverage.md: instructions outside the code')

# ---------------------------------------------------------------- the self-test picture is the ROM's image
o = run(['tools/test_image.py', os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), os.path.join(TMPD, 'ti.png')])
try:
    from PIL import Image, ImageChops
    same_ti = o.returncode == 0 and ImageChops.difference(Image.open(os.path.join(ROOT, 'printer_test_image.png')).convert('L'), Image.open(os.path.join(TMPD, 'ti.png'))).getbbox() is None
    res('test-image', same_ti, 'printer_test_image.png equals tools/test_image.py' if same_ti else 'printer_test_image.png differs from tools/test_image.py')
except ImportError:
    res('test-image', True, 'Pillow missing: not compared')

# ---------------------------------------------------------------- statements known to be wrong must not come back
STALE = ['10 per pixel row', '10 bursts per row', 'regenerates the listing exactly', '30-entry', 'V_FFxx',
         'probably paper', 'Print | 0x0C', 'stops printing within', 'not done: the build only reads', 'Tab_PlaneCombine',
         'reports 0x80 at power-on', "owner's scope", 'waiting for human validation', 'replies 0xFF once', 'was not used and is the reference', 'That is why the code compares against 0x11', 'about 2.5 s after power-on', '103.6 ms', '103–106 ms per poll', 'with a 1 s cam revolution', 'The emulator uses 250 pulses', '`cam_period` = 250', 'end of print (none of these while jammed)', 'could not fit into the print at 1 ms per byte', 'Implied poll period', 'a clock edge the sniffer missed', 'sniffer glitches', 'Sniffer glitches', 'clears image memory and pointers', 'data until the next Init)', 'data until the next Init.', '(0x14) until the next Init |', 'only after a paper jam', '61 µs per bit', 'The tester shows it once', 'clear image memory,', 'block data until Init\n', 'packet error until Init\n', 'about 61 us per bit']
for md in ('README.md', 'Printer_protocol.md', 'src/README.md', 'symbols/README.md', 'emulator/README.md', 'sniffs/README.md', 'real_datalogs/README.md', 'hardware_tests/README.md',
           'symbols/comments.txt', 'symbols/rom_names.csv', 'symbols/ram_bits.csv', 'hardware_tests/printer_tester/printer_tester.ino', 'sniffs/replay_results.md'):
    hits = [x for x in STALE if x in rd(md)]
    res('stale', not hits, '%s: %s' % (md, hits if hits else 'no known-wrong statement'))
tools_files = sorted(f for f in os.listdir(HERE) if f.endswith('.py'))
unlisted = [f for f in tools_files if 'tools/' + f not in readme and f not in ('t870.py',)]
res('tools-listed', not unlisted, 'README lists %d of %d tool scripts%s' % (len(tools_files) - len(unlisted), len(tools_files), (', missing %s' % unlisted) if unlisted else ''))
for d in ('emulator', 'sniffs', 'hardware_tests'):                # each folder's scripts are described in its own README
    rm = rd(d + '/README.md'); scr = sorted(f for f in os.listdir(os.path.join(ROOT, d)) if f.endswith('.py'))
    miss = [f for f in scr if f not in rm]
    res('scripts-' + d, not miss, '%s/README.md describes %d of %d scripts%s' % (d, len(scr) - len(miss), len(scr), (', missing %s' % miss) if miss else ''))

# ---------------------------------------------------------------- tools run
o = run(['tools/check_md5.py', os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), ROM_MD5])
res('check_md5', o.returncode == 0, o.stdout.strip())
o = run(['tools/trace.py', os.path.join(ROOT, 'TMP87C840_Toshiba_printer_ROM.bin'), os.path.join(TMPD, '_plain.asm')])
res('trace.py', o.returncode == 0, 'plain tracer runs (%s)' % (o.stderr.strip().splitlines()[0] if o.stderr else ''))

if SLOW:
    # hardware tester run 3: the idle-reset sweep (test 16) and the Init after Print (test 18), from the capture itself
    sys.path.insert(0, HERE)
    from real_datalogs import decode_bytes, packets as _packets
    _pk, _ = _packets(decode_bytes(os.path.join(ROOT, 'hardware_tests', 'captures', 'Printer_tester_3.sal'))[0])
    kept, gone, init_gap = [], [], []
    for _a, _b, _c in zip(_pk, _pk[1:], _pk[2:]):
        if _a['cmd'] == 4 and _a['L'] == 0 and _b['cmd'] == 15 and _c['cmd'] == 15 and _b['st'] & 4:
            (kept if _c['st'] & 4 else gone).append((_c['t'] - _b['t'] - _b['dur']) * 1e3)
    for _a, _b in zip(_pk, _pk[1:]):
        if _a['cmd'] == 2 and _b['cmd'] == 1:
            init_gap.append('%.1f' % ((_b['t'] - _a['t'] - _a['dur']) * 1e3))
    hwr = rd('hardware_tests/README.md')
    need('hw-t16', hwr, r'0x04 kept after silences up to ([\d.]+) ms, cleared from ([\d.]+) ms', ('%.1f' % max(kept), '%.1f' % min(gone)))
    need('hw-t18', proto, r'an Init ([\d.]+) ms after the end of the Print packet replied `00`.*?an Init ([\d.]+) ms after it replied `0A`', tuple(init_gap[:2]))
    for script, ok_text in (('claims.py', '0 differ'), ('strobe_check.py', 'temp ADC 80 light'), ('pandocs_check.py', 'ADC 80 light'), ('relocation_test.py', 'same behaviour')):
        o = run([script], cwd=os.path.join(ROOT, 'emulator'))
        res('emu-' + script, ok_text in o.stdout, o.stdout.strip().splitlines()[-1] if o.stdout else o.stderr[-200:])
        committed_out = os.path.join(ROOT, 'emulator', script.replace('.py', '_output.txt').replace('_check_output', '_output'))
        if os.path.exists(committed_out):     # the committed output is what the script prints today
            same_out = open(committed_out).read() == o.stdout
            res('emu-fresh', same_out, '%s equals a fresh %s' % (os.path.basename(committed_out), script) if same_out else '%s is stale: rerun %s' % (os.path.basename(committed_out), script))
    o = run(['expected.py'], cwd=os.path.join(ROOT, 'hardware_tests'))
    same_exp = o.returncode == 0 and open(os.path.join(ROOT, 'hardware_tests', 'expected.txt')).read() == o.stdout
    res('hw-expected', same_exp, 'hardware_tests/expected.txt equals a fresh expected.py' if same_exp else 'hardware_tests/expected.txt is stale: rerun expected.py and analyse_tester.py')

# ---------------------------------------------------------------- the owner's notes
# An HTML comment "<!-- CLAUDE-FIXME: ... -->" in a tracked text file is a request from the owner (2026-12-03, as in the
# camera repository). Each open one is printed as a warning (not a failure) until it is done and removed; the README's
# example line ("keep this line as example") stays and is skipped, and so is a note quoted in backticks (a description).
warns = []
tracked = subprocess.run(['git', '-C', ROOT, 'ls-files'], capture_output=True, text=True).stdout.split('\n')
for f in tracked:
    if not f.endswith(('.md', '.txt', '.py', '.csv', '.asm', '.inc', '.html', '.sh', '.m', '.ino')) or f == 'tools/check_repo_consistency.py':
        continue
    try:
        t = open(os.path.join(ROOT, f), encoding='utf-8', errors='replace').read()
    except OSError:
        continue
    for mm in re.finditer(r'CLAUDE-FIXME:?\s*(.*?)\s*(?:-->|$)', t, re.M):
        if 'keep this line as example' in mm.group(1) or '`' in t[max(0, mm.start() - 6):mm.start()]:
            continue
        warns.append('%s:%d: %s' % (f, t.count('\n', 0, mm.start()) + 1, mm.group(1)[:160]))
for w in warns:
    print('%-5s %-14s %s' % ('WARN', 'fixme', w))
if not warns:
    print('%-5s %-14s %s' % ('ok', 'fixme', 'no CLAUDE-FIXME note open (the README example line excepted)'))

print()
print('%d failed, %d warnings' % (len(fails), len(warns)) + ('' if SLOW else ' (emulator checks not re-run; use --slow)'))
sys.exit(len(fails))
