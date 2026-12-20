"""Experiment 4: PaddleOCR-VL (Paddle's document VLM, 0.9B; layout model + VLM that writes each block, tables as HTML),
GPU, native Paddle inference (no vLLM server). Input: the same 200 DPI page images as the other image-based methods.
  paddlevl_html
Run: ..\\.venv_paddlevl\\Scripts\\python exp4_parse_paddlevl.py
"""
import json, shutil, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'pages'
OUT = ROOT / 'exp4_parse_out' / 'paddlevl_html'
PAGES = [6, 8, 9, 10, 11, 13, 14, 15, 16, 17]

from paddleocr import PaddleOCRVL

pipe = PaddleOCRVL(device='gpu')
OUT.mkdir(parents=True, exist_ok=True)
work = Path(tempfile.mkdtemp(prefix='paddlevl_'))     # ASCII path for the native libraries
start = time.time()
log = []
for p in PAGES:
    t0 = time.time()
    img = work / f'p{p:03}.png'
    shutil.copy(SRC / f'p{p:03}.png', img)
    for res in pipe.predict(str(img)):
        md = res.markdown
        text = md['markdown_texts'] if isinstance(md, dict) else str(md)
        (OUT / f'p{p:03}.md').write_text(text, encoding='utf-8')
    log.append({'page': p, 'seconds': round(time.time() - t0, 1)})
    print(p, round(time.time() - t0), 's', flush=True)
(OUT / 'timing.json').write_text(json.dumps({'seconds': round(time.time() - start, 1), 'device': 'gpu',
                                             'per_page': log, 'note': 'first page includes model load'}), encoding='utf-8')
