"""Experiment 4: docling (layout model + TableFormer ACCURATE), per page, two serialisations.
  docling_md    docling's own Markdown export (pipe tables)
  docling_html  docling's own HTML export (tables keep rowspan/colspan)
Run: ..\\.venv_docling\\Scripts\\python exp4_parse_docling.py
"""
import json, time
from io import BytesIO
from pathlib import Path

from docling.datamodel.base_models import DocumentStream, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
from docling.document_converter import DocumentConverter, PdfFormatOption

ROOT = Path(__file__).resolve().parent
PDF = ROOT.parent / '20231101-guide.pdf'
OUT = ROOT / 'exp4_parse_out'
PAGES = [6, 8, 9, 10, 11, 13, 14, 15, 16, 17]

opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
opts.table_structure_options.mode = TableFormerMode.ACCURATE
opts.table_structure_options.do_cell_matching = True
conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts, backend=PyPdfiumDocumentBackend)})

start = time.time()
doc = conv.convert(DocumentStream(name=PDF.name, stream=BytesIO(PDF.read_bytes()))).document
secs = round(time.time() - start, 1)
for name, export in (('docling_md', lambda p: doc.export_to_markdown(page_no=p)),
                     ('docling_html', lambda p: doc.export_to_html(page_no=p))):
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    for p in PAGES:
        (out / f'p{p:03}.md').write_text(export(p), encoding='utf-8')
    (out / 'timing.json').write_text(json.dumps({'seconds': secs, 'pages': 'whole document (21 pages)', 'device': 'cpu'}), encoding='utf-8')
print('docling', secs, 's')
