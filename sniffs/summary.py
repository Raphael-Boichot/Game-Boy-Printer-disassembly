"""Summary of replay_sniffs.py results: python3 sniffs/summary.py RESULT_DIR > sniffs/replay_results.md"""
import glob, json, os, sys
NAMES = {1: 'INIT', 2: 'PRINT', 4: 'DATA', 8: 'BREAK', 15: 'INQUIRY'}
# The only games whose polling is known: the Game Boy Camera code (camera disassembly, docs 17.10), also used by the
# Hello Kitty Pocket Camera. Other games may poll at any rate and pause in the middle of a print, so for them the
# replay's evenly spread polls carry no timing meaning.
CAMERA = ('Game Boy Camera', 'Game Boy Camera 2', 'Hello Kitty Pocket Camera')
NOT_A_PRINTER = ('Game Boy Camera on BitBoy',)       # the printer side is a BitBoy, a printer stand-in
if len(sys.argv) < 2:
    sys.exit(__doc__)
files = sorted(f for f in glob.glob(os.path.join(sys.argv[1], '*.json')) if isinstance(json.load(open(f)), dict))
tot = dict(cap=0, pk=0, same=0, glitch=0); bb = dict(cap=0, pk=0, same=0)
rows = []; prints = []; silences = []; waits = []
for f in files:
    d = json.load(open(f)); name = d['capture'][:-4].replace('_sniffer', '').replace('_sniff', '')
    diff = [r for r in d['rows'] if not r['same']]
    gl = [r for r in diff if r['real'] == [0x40, 0x83]]
    other = [r for r in diff if r['real'] != [0x40, 0x83]]
    if name in NOT_A_PRINTER:
        bb['cap'] += 1; bb['pk'] += len(d['rows']); bb['same'] += len(d['rows']) - len(diff)
    else:
        tot['cap'] += 1; tot['pk'] += len(d['rows']); tot['same'] += len(d['rows']) - len(diff); tot['glitch'] += len(gl)
    rows.append('| %s%s | %s | %d | %d | %s | %s |' % (name, ' (BitBoy, not a printer)' if name in NOT_A_PRINTER else '', 'Double' if d['byte_us'] == 500 else 'Normal', len(d['rows']),
                len(d['rows']) - len(diff), len(gl) or '', ', '.join('#%d %s real %s emu %s' % (r['i'], NAMES.get(r['cmd'], r['cmd']),
                ' '.join('%02X' % v for v in r['real']), ' '.join('%02X' % v for v in r['emu'])) for r in other) or ''))
    for r in d['rows']:
        if r.get('silence_ms'): silences.append((name, r['i'], r['silence_ms']))
        if r.get('wait_ms', 0) > 1: waits.append((name, r['i'], r['wait_ms']))
    for p in d['prints']:
        prints.append((name, p))
print('Replayed %d captures with a real printer, %d packets: %d replies identical to the firmware in the emulator, %d broken 0x81 (`40 83`, printer serial-port errors while printing), %d other differences.\n'
      % (tot['cap'], tot['pk'], tot['same'], tot['glitch'], tot['pk'] - tot['same'] - tot['glitch']))
print('Also replayed: %d capture with a BitBoy (a printer stand-in) in place of the printer, %d packets, %d replies identical.\n' % (bb['cap'], bb['pk'], bb['same']))
print('| Capture | Link | Packets | Identical | Printer serial errors | Other differences |\n|---|---|---|---|---|---|')
print('\n'.join(rows))
print('\n### Prints: busy time in the emulator and the busy replies of the capture\n')
print('The captures have no timestamps. Only the Game Boy Camera code (also in the Hello Kitty Pocket Camera) has a known poll period, '
      '100.5 ms (the owner\'s real-time capture, Printer_protocol.md section 15; camera disassembly docs 17.11), so only its prints give a timing check: emulated busy time / busy polls. '
      'Other games may poll at any rate and pause within a print; for them the count of busy replies is only an order of events.\n')
print('| Capture | PRINT packet | Copies, margins, palette, exposure | Busy in the emulator | Busy replies in the capture | Emulated busy / busy polls (Camera code only) |\n|---|---|---|---|---|---|')
for name, p in prints:
    print('| %s | #%d | %s | %s | %s | %s |' % (name, p['packet'], ', '.join('%02X' % v for v in p['args']),
          '%.2f s' % (p['busy_ms'] / 1000) if p['busy_ms'] else '-', p['busy_polls'] or 'none: no packet until the print is over',
          '%.0f ms' % p['poll_period_ms'] if p['poll_period_ms'] and name in CAMERA else ''))
print('\n### Silences the idle reset needed (0x04 dropped with no Init in the capture)\n')
reset = [x for x in silences if x[2] < 1000]
after_wait = [x for x in silences if x[2] >= 1000]
if reset:
    v = [x[2] for x in reset]
    print('%d cases needed %.0f to %.0f ms of silence after the last byte (the firmware: 13 ticks of 10.24 ms, about 123-133 ms; the replay steps in 1 ms): %s.\n'
          % (len(v), min(v), max(v), ', '.join('%s #%d %.0f ms' % x for x in reset)))
if after_wait:
    print('%d more came after a game had waited out a print with no packet (%s): the reset happened during that wait.\n'
          % (len(after_wait), ', '.join('%s #%d' % x[:2] for x in after_wait)))
print('\n### Games that send nothing while the printer is busy\n')
long_waits = [x for x in waits if x[2] >= 500]
print('The next packet came only after the job had ended, so the emulator ran its job to the end before sending it (the time is the '
      'emulated job, not the game\'s wait, which is not known): %s. The shorter runs of other captures (under 0.5 s) only align the end '
      'of a job to the first idle reply.' % (', '.join('%s #%d' % (x[0], x[1]) for x in long_waits) or 'none'))
