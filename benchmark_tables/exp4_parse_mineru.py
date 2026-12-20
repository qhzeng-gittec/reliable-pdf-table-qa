"""Experiment 4: MinerU 4.x, run locally (`mineru-kit parse`, never --remote), one page at a time.
Output Markdown keeps tables as HTML.
  mineru_flash     tier "flash"    (small layout/OCR/table models)
  mineru_standard  tier "standard" (hybrid with the MinerU vision-language model, effort "high")
Run: ..\\.venv_mineru\\Scripts\\python exp4_parse_mineru.py <flash|standard|advanced>
"""
import json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'exp4_parse_out'
PAGES = [6, 8, 9, 10, 11, 13, 14, 15, 16, 17]
TIER = sys.argv[1]
NAME = f'mineru_{TIER}'

work = Path(tempfile.mkdtemp(prefix='mineru_'))
pdf = work / 'guide.pdf'
shutil.copy(ROOT.parent / '20231101-guide.pdf', pdf)
exe = Path(sys.executable).parent / 'mineru-kit.exe'
(OUT / NAME).mkdir(parents=True, exist_ok=True)
start = time.time()
log = []
for p in PAGES:
    out = work / f'p{p:03}'
    t0 = time.time()
    r = subprocess.run([str(exe), 'parse', str(pdf), '-o', str(out), '--tier', TIER, '--pages', str(p)],
                       env=dict(os.environ, PYTHONIOENCODING='utf-8'), capture_output=True, text=True, encoding='utf-8')
    mds = list(out.rglob('*.md'))
    if r.returncode or not mds:
        print('FAILED', p, r.returncode, (r.stderr or r.stdout)[-1500:], flush=True)
        continue
    md = mds[0].read_text(encoding='utf-8')
    md = re.sub(r'data:image/[a-z]+;base64,[A-Za-z0-9+/=]+', 'image', md)   # embedded page/figure images: not text
    (OUT / NAME / f'p{p:03}.md').write_text(md, encoding='utf-8')
    log.append({'page': p, 'seconds': round(time.time() - t0, 1)})
    print(NAME, p, round(time.time() - t0), 's', flush=True)
(OUT / NAME / 'timing.json').write_text(json.dumps({'seconds': round(time.time() - start, 1), 'device': 'cuda',
                                                    'per_page': log, 'note': 'one process per page, includes model load'}), encoding='utf-8')
