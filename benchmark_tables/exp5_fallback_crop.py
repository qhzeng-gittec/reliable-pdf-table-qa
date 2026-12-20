"""Render highlighted original-table fallback images when R1_auto abstains on a cell.

Given (table_id, page_no, table_bbox, row_label, col_label), crops the original PDF table at 220 DPI
and overlays a translucent row band, column band, and intersection box so the user can verify the
exact value on the original table in one glance.
"""
from pathlib import Path
import fitz
from PIL import Image, ImageDraw

from common import PDF, ROOT, read_json
from pdf_verify import _find

DPI = 220
SCALE = DPI / 72.0

TABLE_BBOX_MAP = {
    'T06': 'p006_matrix_1', 'T08': 'p008_matrix_2', 'T09': 'p009_matrix_1', 'T10': 'p010_matrix_1',
    'T11': 'p011_matrix_1', 'T13': 'p013_matrix_1', 'T14': 'p014_simple_18', 'T15': 'p015_matrix_1',
    'T16': 'p016_matrix_1', 'T17': 'p017_matrix_1',
    'H03': 'p003_matrix_1', 'H07': 'p007_matrix_1', 'H08a': 'p008_matrix_1', 'H10b': 'p010_matrix_2',
    'H11b': 'p011_matrix_2', 'H12': 'p012_matrix_1', 'H12p': 'p012_simple_17', 'H18': 'p018_matrix_1',
}


def _to_px(rect, clip):
    return (
        max(0, round((rect.x0 - clip.x0) * SCALE)),
        max(0, round((rect.y0 - clip.y0) * SCALE)),
        round((rect.x1 - clip.x0) * SCALE),
        round((rect.y1 - clip.y0) * SCALE),
    )


def render_fallback_crop(pdf_doc, tid: str, page_no: int, row_label: str, col_label: str, out_path: Path):
    """Save a cropped source table PNG with translucent row & column highlight bands."""
    bboxes = {t['id']: t['bbox'] for t in read_json(ROOT / 'geometry/tables.json')}
    bx0, by0, bx1, by1 = bboxes[TABLE_BBOX_MAP[tid]]
    pg = pdf_doc[page_no - 1]
    clip = fitz.Rect(max(0, bx0 - 8), max(0, by0 - 24), min(pg.rect.x1, bx1 + 8), min(pg.rect.y1, by1 + 16))
    pix = pg.get_pixmap(dpi=DPI, clip=clip)
    base = Image.frombytes('RGB', [pix.width, pix.height], pix.samples).convert('RGBA')
    overlay = Image.new('RGBA', base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    leaf_row = row_label.split(' > ')[-1]
    row_hits = [r for r in _find(pg, leaf_row) if clip.y0 - 4 <= r.y0 <= clip.y1 + 4]
    row_rect = min(row_hits, key=lambda r: r.y0) if row_hits else None

    leaf_col = col_label.split(' / ')[-1]
    col_hits = [
        r for r in _find(pg, leaf_col)
        if clip.y0 - 10 <= r.y0 <= (row_rect.y0 + 2 if row_rect else clip.y1)
        and r.x0 >= clip.x0 + 40
    ]
    col_rect = max(col_hits, key=lambda r: r.y0) if col_hits else None

    row_band = None
    if row_rect is not None:
        _, ry0, _, ry1 = _to_px(row_rect, clip)
        pad_y = round(5 * SCALE)
        row_band = (0, max(0, ry0 - pad_y), base.width, min(base.height, ry1 + pad_y))
        draw.rectangle(row_band, fill=(255, 193, 7, 58))

    col_band = None
    if col_rect is not None:
        cx0, cy0, cx1, _ = _to_px(col_rect, clip)
        pad_x = round(14 * SCALE)
        col_band = (max(0, cx0 - pad_x), max(0, cy0 - 4), min(base.width, cx1 + pad_x), base.height)
        draw.rectangle(col_band, fill=(37, 99, 235, 42))

    if row_band and col_band:
        inter = (col_band[0], row_band[1], col_band[2], row_band[3])
        draw.rectangle(inter, fill=(239, 68, 68, 45), outline=(220, 38, 38, 230), width=3)
    elif row_band:
        draw.rectangle(row_band, outline=(217, 119, 6, 220), width=3)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.alpha_composite(base, overlay).convert('RGB').save(out_path)
    return out_path
