"""Replay every capture with its link rate (sniffs/link_rate.csv) on N workers.

usage: python3 sniffs/run_all.py CAPTURE_DIR OUT_DIR [workers] [--resume]   (--resume keeps results already written)
"""
import csv, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
cap_dir, out_dir = sys.argv[1], sys.argv[2]
workers = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 2
os.makedirs(out_dir, exist_ok=True)
rates = list(csv.DictReader(open(os.path.join(HERE, 'link_rate.csv'), encoding='utf-8')))
def one(r):
    out = os.path.join(out_dir, r['capture'][:-4] + '.json')
    if os.path.exists(out) and '--resume' in sys.argv:
        return 'kept ' + r['capture']
    p = subprocess.run([sys.executable, os.path.join(HERE, 'replay_sniffs.py'), os.path.join(cap_dir, r['capture']), out, '90', r['byte_us']],
                       capture_output=True, text=True)
    line = (p.stdout.strip() or p.stderr.strip()[-300:])
    print(line, flush=True)
    return line
with ThreadPoolExecutor(workers) as ex:
    list(ex.map(one, sorted(rates, key=lambda r: -os.path.getsize(os.path.join(cap_dir, r['capture'])))))
print('ALL DONE', flush=True)
