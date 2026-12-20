"""Experiment 4: PaddleOCR PP-StructureV3 (layout detection + OCR + table structure recognition), on the 200 DPI page
images, CPU. Output is Markdown with tables as HTML (rowspan/colspan).
  paddle_html
Run: ..\\.venv_paddle\\Scripts\\python exp4_parse_paddle.py
"""
import json, shutil, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'pages'
OUT = ROOT / 'exp4_parse_out' / 'paddle_html'
PAGES = [6, 8, 9, 10, 11, 13, 14, 15, 16, 17]

from paddleocr import PPStructureV3

pipe = PPStructureV3(use_doc_orientation_classify=False, use_doc_unwarping=False, device='cpu',
                     enable_mkldnn=False)   # paddle 3.3.1 oneDNN bug: ConvertPirAttribute2RuntimeAttribute
OUT.mkdir(parents=True, exist_ok=True)
work = Path(tempfile.mkdtemp(prefix='paddle_'))       # ASCII path for the native libraries
start = time.time()
for p in PAGES:
    img = work / f'p{p:03}.png'
    shutil.copy(SRC / f'p{p:03}.png', img)
    for res in pipe.predict(str(img)):
        md = res.markdown
        text = md['markdown_texts'] if isinstance(md, dict) else str(md)
        (OUT / f'p{p:03}.md').write_text(text, encoding='utf-8')
    print(p, round(time.time() - start), 's', flush=True)
(OUT / 'timing.json').write_text(json.dumps({'seconds': round(time.time() - start, 1), 'device': 'cpu', 'pages': PAGES}), encoding='utf-8')
