"""Parse the Arduino captures of mofosyne/GameboyPrinterSniffer (RealCapture/*.txt).

Each packet line: the bytes the Game Boy sent, except the last two, which are the
printer's replies (0x81, status). Comment lines '// N : TYPE' precede each packet.
"""
import os, re, sys

def parse(path):
    pk = []; label = None; meta = {}
    for ln in open(path, encoding='utf-8', errors='replace'):
        ln = ln.strip()
        m = re.match(r'//\s*(\d+)\s*:\s*(\w+)', ln)
        if m:
            label = m.group(2); continue
        m = re.match(r'//\s*(GAME|NOTE|DATE|AUTHOR)\s*:\s*(.*)', ln)
        if m:
            meta.setdefault(m.group(1), m.group(2).strip()); continue
        if ln.startswith('//') or not ln:
            continue
        b = [int(x, 16) for x in re.findall(r'\b[0-9A-Fa-f]{2}\b', ln)]
        if b:
            pk.append((label, b)); label = None
    return meta, pk

def fields(b):
    """Split one packet: sync, cmd, comp, length (LE), payload, checksum (LE), replies."""
    sync = b[0:2]; cmd, comp = b[2], b[3]
    n = b[4] | (b[5] << 8)
    payload = b[6:6 + n]
    cks = b[6 + n] | (b[7 + n] << 8) if len(b) >= 8 + n else None
    rep = b[-2:]
    return dict(sync=sync, cmd=cmd, comp=comp, n=n, payload=payload, cks=cks, reply=rep,
                total_ok=(len(b) == 10 + n), sum=(sum(b[2:6 + n]) & 0xFFFF))

if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    d = sys.argv[1]
    for f in sorted(os.listdir(d)):
        meta, pk = parse(os.path.join(d, f))
        bad = []
        for i, (lab, b) in enumerate(pk):
            x = fields(b)
            if x['sync'] != [0x88, 0x33]: bad.append((i, 'sync'))
            if not x['total_ok']: bad.append((i, 'length %d vs %d bytes' % (x['n'], len(b))))
            elif x['cks'] != x['sum']: bad.append((i, 'checksum'))
            if x['reply'][0] != 0x81: bad.append((i, 'reply0 %02X' % x['reply'][0]))
        print('%-55s %4d packets, %d anomalies %s' % (f[:55], len(pk), len(bad), bad[:4]))
