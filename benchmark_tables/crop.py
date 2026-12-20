"""Render a high-resolution crop of each selected table (used by the harness, step 2)."""
import fitz
from common import *

bboxes = {t['id']: t['bbox'] for t in read_json(ROOT / 'geometry/tables.json')}
SRC = {'T06': 'p006_matrix_1', 'T08': 'p008_matrix_2', 'T09': 'p009_matrix_1', 'T10': 'p010_matrix_1',
       'T11': 'p011_matrix_1', 'T13': 'p013_matrix_1', 'T14': 'p014_simple_18', 'T15': 'p015_matrix_1',
       'T16': 'p016_matrix_1', 'T17': 'p017_matrix_1'}
# small top margin so the section title above the grid stays in the crop
doc = fitz.open(PDF)
(ROOT / 'crops').mkdir(exist_ok=True)
for tid, src in SRC.items():
    x0, y0, x1, y1 = bboxes[src]
    page = doc[TABLES[tid]['page'] - 1]
    clip = fitz.Rect(max(0, x0 - 8), max(0, y0 - 30), min(page.rect.x1, x1 + 8), min(page.rect.y1, y1 + 30))
    page.get_pixmap(dpi=300, clip=clip).save(ROOT / 'crops' / f'{tid}.png')
    print(tid, src, [round(v) for v in clip])
