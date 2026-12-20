"""Experiment 4 (parser comparison): rule-based parsers that run in the main Python.
Each method writes one Markdown file per PDF page: exp4_parse_out/<method>/p006.md

  plumber_text     pdfplumber layout text (the text baseline of all earlier experiments)
  plumber_tables   pdfplumber extract_tables() -> Markdown pipe tables (+ the page's non-table text)
  pymupdf_tables   PyMuPDF page.find_tables() -> Markdown
  pymupdf4llm      pymupdf4llm.to_markdown() for the page (its own table detection)
  camelot_stream   Camelot stream mode (whitespace-based, for tables without ruling lines) -> Markdown

Run: python exp4_parse_simple.py [method ...]
"""
import sys, time, warnings
from common import *

warnings.filterwarnings('ignore')
OUT = ROOT / 'exp4_parse_out'
PAGES_USED = sorted({v['page'] for v in TABLES.values()})


def md_table(rows):
    """Render a list of row lists as a Markdown pipe table. None (merged/empty) becomes an empty cell."""
    rows = [[('' if c is None else str(c)).replace('\n', ' ').replace('|', '/').strip() for c in r] for r in rows]
    if not rows:
        return ''
    n = max(len(r) for r in rows)
    rows = [r + [''] * (n - len(r)) for r in rows]
    lines = ['| ' + ' | '.join(rows[0]) + ' |', '|' + '---|' * n]
    lines += ['| ' + ' | '.join(r) + ' |' for r in rows[1:]]
    return '\n'.join(lines)


def plumber_text(page):
    return page_text(page)


def plumber_tables(page):
    import pdfplumber
    with pdfplumber.open(PDF) as pdf:
        p = pdf.pages[page - 1]
        tables = p.find_tables()
        parts = []
        # page text outside the tables, so titles and footnotes are kept
        outside = p
        for t in tables:
            outside = outside.outside_bbox(t.bbox)
        parts.append(outside.extract_text() or '')
        for i, t in enumerate(tables, 1):
            parts.append(f'\nTable {i}:\n' + md_table(t.extract()))
        return '\n'.join(parts)


def pymupdf_tables(page):
    import pymupdf
    doc = pymupdf.open(PDF)
    p = doc[page - 1]
    tabs = p.find_tables()
    parts = []
    rects = [pymupdf.Rect(t.bbox) for t in tabs.tables]
    # text blocks outside the tables
    for b in p.get_text('blocks'):
        if not any(pymupdf.Rect(b[:4]).intersects(r) for r in rects):
            parts.append(b[4].strip())
    for i, t in enumerate(tabs.tables, 1):
        parts.append(f'\nTable {i}:\n' + md_table(t.extract()))
    return '\n'.join(parts)


def pymupdf4llm_md(page):
    import pymupdf4llm
    return pymupdf4llm.to_markdown(str(PDF), pages=[page - 1], show_progress=False)


def camelot_stream(page):
    import camelot, pdfplumber
    tables = camelot.read_pdf(str(PDF), pages=str(page), flavor='stream')
    with pdfplumber.open(PDF) as pdf:
        p = pdf.pages[page - 1]
        outside = p
        for t in tables:   # camelot bbox is (x1, y1, x2, y2) with origin bottom-left
            x1, y1, x2, y2 = t._bbox
            outside = outside.outside_bbox((max(0, x1), max(0, p.height - y2), min(p.width, x2), min(p.height, p.height - y1)))
        text = outside.extract_text() or ''
    parts = [text]
    for i, t in enumerate(tables, 1):
        parts.append(f'\nTable {i}:\n' + md_table(t.df.values.tolist()))
    return '\n'.join(parts)


METHODS = {'plumber_text': plumber_text, 'plumber_tables': plumber_tables, 'pymupdf_tables': pymupdf_tables,
           'pymupdf4llm': pymupdf4llm_md, 'camelot_stream': camelot_stream}

if __name__ == '__main__':
    import shutil
    # camelot/pdfminer cannot open a path containing non-ASCII folders on some setups: work on an ASCII copy
    tmp = Path(tempfile.gettempdir()) / 'hsbc_guide_20231101.pdf'
    shutil.copy(PDF, tmp)
    PDF = tmp
    for name in sys.argv[1:] or METHODS:
        out = OUT / name
        out.mkdir(parents=True, exist_ok=True)
        start = time.time()
        for page in PAGES_USED:
            (out / f'p{page:03}.md').write_text(METHODS[name](page), encoding='utf-8')
        write_json(out / 'timing.json', {'seconds': round(time.time() - start, 1), 'pages': PAGES_USED})
        print(name, f'{time.time() - start:.1f}s', flush=True)
