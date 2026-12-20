"""Experiment 4: Marker 2.2 in mode "fast" (Indra ONNX layout/OCR + PDF text layer + table reconstruction), no LLM.
Marker's GPU default "balanced" mode needs a vLLM server for its Surya VLM, which does not run on Windows; "fast" is
what Marker itself uses when no such server is available.
  marker_md    Marker's Markdown output
(output_format='html' was tried too: in fast mode it returned exactly the same Markdown for all 10 pages, so it is not
kept as a separate method.)
Run: ..\\.venv_marker\\Scripts\\python exp4_parse_marker.py
"""
import json, shutil, tempfile, time
from pathlib import Path

from marker.converters.pdf import PdfConverter
from marker.models import create_model_dict
from marker.output import text_from_rendered

ROOT = Path(__file__).resolve().parent
PDF = Path(tempfile.gettempdir()) / 'hsbc_guide_20231101.pdf'      # ASCII path
shutil.copy(ROOT.parent / '20231101-guide.pdf', PDF)
OUT = ROOT / 'exp4_parse_out'
PAGES = [6, 8, 9, 10, 11, 13, 14, 15, 16, 17]

models = create_model_dict()
for fmt in ('markdown',):
    name = 'marker_md' if fmt == 'markdown' else 'marker_html'
    (OUT / name).mkdir(parents=True, exist_ok=True)
    start = time.time()
    for p in PAGES:
        conv = PdfConverter(artifact_dict=models, config={'output_format': fmt, 'page_range': [p - 1],
                                                          'disable_image_extraction': True, 'use_llm': False,
                                                          'mode': 'fast'})
        text, _, _ = text_from_rendered(conv(str(PDF)))
        (OUT / name / f'p{p:03}.md').write_text(text, encoding='utf-8')
        print(name, p, len(text), flush=True)
    (OUT / name / 'timing.json').write_text(json.dumps({'seconds': round(time.time() - start, 1), 'mode': 'fast'}), encoding='utf-8')
