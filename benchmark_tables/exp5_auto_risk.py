"""Zero-prior automatic cell risk detector (R1_auto) for selective table answering.

Unlike exp5_signals.py (offline exploratory analysis), this module uses ZERO information from gold.json
(neither the list of rows nor expected column counts) and ZERO document-specific header keywords
(does not read geometry/detected.json). Given only:
  1. the raw PDF page (PyMuPDF text/font spans), and
  2. MinerU's parsed Markdown/HTML for that page,
it builds a structural risk assessment for any queried (row_label, col_label) cell.
"""
from dataclasses import dataclass
import re
import fitz
from bs4 import BeautifulSoup

from common import PDF, ROOT, norm_key, norm_value, page_text
from exp4_read import html_table_grid
from pdf_verify import VALUE_TOKEN, _find, label_key_full, row_line

TICK_RE = re.compile(r'^[✓✔√✕×•\ufffd]+(?:\s*[\d,]+)?$')
BAD_COMMA_AMT_RE = re.compile(r'(?:HK|US|RMB)\$?\s*\d+,\d{1,2}(?!\d)', re.I)
GARBLED_COLLISION_RE = re.compile(r'[a-z]\$\d|(?<![A-Za-z])(?:[A-Za-z]\s){3,}[A-Za-z](?![A-Za-z])')


@dataclass
class ParsedTable:
    kind: str               # 'html' or 'pipe'
    grid: list              # list[list[str]]
    row_headers: list       # list[list[str]]: active column headers above each row
    is_header: list         # list[bool]: whether row r is a header/banner row


def _clean(s):
    s = re.sub(r'<[^>]+>', ' ', str(s or ''))
    return ' '.join(s.split())


def _is_header_or_banner_row(cells, r_idx):
    """Detect genuine table column header rows or full-row title banners (never fee data rows)."""
    if len(cells) < 2:
        return False
    c0 = label_key_full(cells[0])
    vals = [c.strip() for c in cells[1:] if c.strip()]
    if not vals:
        return False
    # A row with any fee/Waived/N/A/Free value token is a data row, except row 0 of a headerless pipe table
    if any(VALUE_TOKEN.search(v) for v in vals):
        return False
    # Full-width section banner spanned across all columns (e.g. <td colspan="6">A1. General services</td>)
    if len(cells) > 2 and len(set([cells[0].strip()] + vals)) == 1:
        return True
    # Explicit column header row: first column is empty or "Item"/"Items", or top header block (rows 0..2)
    if c0 in ('', 'item', 'items'):
        return True
    return r_idx == 0


def _assign_headers(grid):
    if not grid:
        return [], [], []
    ncols = max(len(r) for r in grid)
    norm_grid = [r + [''] * (ncols - len(r)) for r in grid]
    hdr_flags = [_is_header_or_banner_row(row, i) for i, row in enumerate(norm_grid)]
    cur = norm_grid[0][:]
    row_headers = []
    for i, row in enumerate(norm_grid):
        if hdr_flags[i]:
            vals = [c.strip() for c in row[1:] if c.strip()]
            is_banner = len(row) > 2 and len(set([row[0].strip()] + vals)) == 1
            if not is_banner:
                if i > 0 and hdr_flags[i - 1]:
                    prev = norm_grid[i - 1]
                    cur = [
                        (f'{prev[j]} / {row[j]}'.strip(' /') if prev[j] and prev[j] != row[j] else (row[j] or prev[j]))
                        for j in range(ncols)
                    ]
                else:
                    cur = row[:]
        row_headers.append(cur[:])
    return norm_grid, row_headers, hdr_flags


def extract_parsed_tables(md_text):
    """Parse all HTML <table> and Markdown pipe tables on a MinerU page without external metadata."""
    tables = []
    for tbl in BeautifulSoup(md_text, 'html.parser').find_all('table'):
        raw_grid = html_table_grid(tbl)
        if not raw_grid:
            continue
        txt_grid = [[_clean(txt) for txt, _ in row] for row in raw_grid]
        norm_grid, rheaders, hflags = _assign_headers(txt_grid)
        tables.append(ParsedTable('html', norm_grid, rheaders, hflags))

    block = []
    for line in md_text.splitlines() + ['']:
        if line.lstrip().startswith('|'):
            block.append(line)
            continue
        if len(block) >= 2:
            rows = [[_clean(x) for x in l.strip().strip('|').split('|')] for l in block]
            rows = [r for r in rows if not all(re.fullmatch(r':?-+:?', x) for x in r)]
            if rows:
                norm_grid, rheaders, hflags = _assign_headers(rows)
                tables.append(ParsedTable('pipe', norm_grid, rheaders, hflags))
        block = []
    return tables


def _is_tick_matrix(grid, hflags):
    vals = [c.strip() for i, r in enumerate(grid) if not hflags[i] for c in r[1:] if c.strip()]
    if not vals:
        return False
    ticks = sum(bool(TICK_RE.match(v)) for v in vals)
    fees = sum(bool(VALUE_TOKEN.search(v)) for v in vals)
    return ticks >= 0.5 * len(vals) and fees <= 0.1 * len(vals)


def _match_row_in_table(pt: ParsedTable, row_label: str):
    parts = [p.strip() for p in row_label.split(' > ') if p.strip()]
    leaf_k = label_key_full(parts[-1])[:40]
    parent_k = label_key_full(parts[0])[:30] if len(parts) > 1 else ''
    if len(leaf_k) < 3:
        return None
    labels = [label_key_full(r[0]) if r else '' for r in pt.grid]
    start = 0
    if parent_k and parent_k != leaf_k:
        p_hit = next((i for i, lk in enumerate(labels) if parent_k[:18] in lk), None)
        if p_hit is not None:
            start = p_hit
    for probe in (leaf_k, leaf_k[:15]):
        if len(probe) < 3:
            continue
        for i in range(start, len(labels)):
            if not pt.is_header[i] and probe in labels[i]:
                return i
        for i in range(0, start):
            if not pt.is_header[i] and probe in labels[i]:
                return i
    return None


def _match_col_in_headers(headers: list, col_label: str):
    if len(headers) == 2:
        return 1
    parts = [p.strip() for p in col_label.split(' / ') if p.strip() and p.strip().lower() != 'charge']
    leaf = label_key_full(parts[-1]) if parts else label_key_full(col_label)
    parent = label_key_full(parts[0]) if len(parts) > 1 else ''
    if not leaf:
        return None
    candidates = []
    for j in range(1, len(headers)):
        hk = label_key_full(headers[j])
        if not hk:
            continue
        leaf_hit = (leaf in hk) or (hk in leaf and len(hk) >= 4) or (len(leaf) >= 10 and leaf[:10] in hk)
        if not leaf_hit:
            continue
        window = label_key_full(' '.join(headers[max(1, j - 1):min(len(headers), j + 2)]))
        parent_score = 0
        if parent:
            grams = [parent[k:k + 4] for k in range(0, max(1, len(parent) - 3), 2)]
            parent_score = sum(g in window for g in grams)
        exact_score = 2 if hk == leaf or hk.endswith(leaf) else 1
        candidates.append((parent_score, exact_score, -len(hk), j))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    return candidates[0][3]


def locate_cell(tables: list, row_label: str, col_label: str):
    """Find best (ParsedTable, row_idx, col_idx) for a queried (row_label, col_label)."""
    best = None
    for pt in tables:
        r_idx = _match_row_in_table(pt, row_label)
        if r_idx is None:
            continue
        c_idx = _match_col_in_headers(pt.row_headers[r_idx], col_label)
        has_vals = any(c.strip() for c in pt.grid[r_idx][1:])
        score = (1 if c_idx is not None else 0, 1 if has_vals else 0, len(pt.grid[r_idx]))
        if best is None or score > best[0]:
            best = (score, pt, r_idx, c_idx)
    if best is None:
        return None, None, None
    return best[1], best[2], best[3]


def _pdf_superscripts(pg):
    spans = [
        s
        for b in pg.get_text('dict')['blocks']
        for l in b.get('lines', [])
        for s in l.get('spans', [])
        if s.get('text', '').strip()
    ]
    out = []
    for s in spans:
        if not re.match(r'\d', s['text'].strip()):
            continue
        for a in spans:
            if a is s:
                continue
            small = s['size'] < 0.85 * a['size'] or bool(s['flags'] & 1)
            touching = -0.5 < s['bbox'][0] - a['bbox'][2] < 2.0
            overlap = min(s['bbox'][3], a['bbox'][3]) - max(s['bbox'][1], a['bbox'][1]) > 0
            if small and touching and overlap and re.search(r'\d\s*$', a['text']):
                out.append(s['bbox'])
                break
    return out


def _pdf_left_lines_and_right_ys(pg):
    """Extract left-column phrase lines and distinct y-levels of right-side printed VALUE_TOKENs."""
    words = pg.get_text('words')
    w_page = pg.rect.width
    left_buckets = {}
    right_ys = []
    for x0, y0, x1, y1, txt, *_ in words:
        yc = round((y0 + y1) / 2, 1)
        if x0 < w_page * 0.28:
            bucket = round(yc / 3) * 3
            left_buckets.setdefault(bucket, []).append((x0, y0, x1, y1, txt))
        if x0 > w_page * 0.28 and VALUE_TOKEN.search(txt):
            if all(abs(yc - ry) > 4 for ry in right_ys):
                right_ys.append(yc)
    left_lines = []
    for _, ws in sorted(left_buckets.items()):
        ws.sort(key=lambda w: w[0])
        phrase = ' '.join(w[4] for w in ws)
        k = label_key_full(phrase)
        yc = sum((w[1] + w[3]) / 2 for w in ws) / len(ws)
        if len(k) >= 6:
            left_lines.append((yc, k))
    right_ys.sort()
    return left_lines, right_ys


def _multi_rows_glued(prow, left_lines, right_ys):
    """True when one parsed row spans >=2 distinct right-side fee y-rows AND packs >=2 value tokens per cell."""
    non_empty_cells = [c.strip() for c in prow[1:] if c.strip()]
    if not non_empty_cells:
        return False
    # Check if value cells cram multiple separate value tokens (excluding explicit sub-account breakdowns)
    multi_val_cells = sum(
        len(VALUE_TOKEN.findall(c)) >= 2 and 'sub-account' not in c.lower() and 'overdue' not in c.lower()
        for c in non_empty_cells
    )
    if multi_val_cells == 0:
        return False
    lk = label_key_full(prow[0])
    used_spans = []
    matched_ys = []
    for yc, rk in left_lines:
        if not any(abs(ry - yc) <= 6 for ry in right_ys):
            continue
        probe = rk[:20]
        if len(probe) < 10:
            continue
        pos = lk.find(probe)
        if pos < 0:
            continue
        end = pos + len(probe)
        if any(not (end <= s0 or pos >= s1) for s0, s1 in used_spans):
            continue
        used_spans.append((pos, end))
        matched_ys.append(yc)
    if len(matched_ys) < 2:
        return False
    return (max(matched_ys) - min(matched_ys)) >= 10


def _locate_row_rect(pg, row_label):
    leaf = row_label.split(' > ')[-1]
    rects = sorted(_find(pg, leaf), key=lambda r: r.y0)
    return rects[0] if rects else None


def _col_x_band(pg, headers, col_idx, row_rect):
    if row_rect is None or col_idx is None or col_idx >= len(headers) or len(headers) < 3:
        return None
    # Group duplicate leaf headers (e.g. repeated "Current" under different currencies) in left-to-right order
    leaf_names = [headers[j].split(' / ')[-1].strip() for j in range(1, len(headers))]
    if len(set(leaf_names)) < len(leaf_names):
        return None
    centres = []
    for j in range(1, len(headers)):
        h_leaf = headers[j].split(' / ')[-1].strip()
        rs = [r for r in _find(pg, h_leaf) if r.y1 <= row_rect.y0 + 2 and r.x0 > row_rect.x0 - 10]
        if rs:
            best_r = max(rs, key=lambda r: r.y0)
            centres.append(((best_r.x0 + best_r.x1) / 2, j, best_r))
    target = next((item for item in centres if item[1] == col_idx), None)
    if target is None or len(centres) < 2:
        return None
    centres.sort(key=lambda x: x[0])
    pos = [x[1] for x in centres].index(col_idx)
    left = (centres[pos - 1][0] + centres[pos][0]) / 2 if pos > 0 else target[2].x0 - 25
    right = (centres[pos][0] + centres[pos + 1][0]) / 2 if pos + 1 < len(centres) else target[2].x1 + 25
    return left, right


class PageRiskAnalyzer:
    """Precomputes zero-prior page features once per (PDF, page_no, mineru_md)."""

    def __init__(self, pdf_doc, page_no: int, mineru_md: str, layout_text: str = None):
        self.page_no = page_no
        self.pg = pdf_doc[page_no - 1]
        self.tables = extract_parsed_tables(mineru_md)
        self.tick_flags = {id(pt): _is_tick_matrix(pt.grid, pt.is_header) for pt in self.tables}
        self.sups = _pdf_superscripts(self.pg)
        self.left_lines, self.right_ys = _pdf_left_lines_and_right_ys(self.pg)
        self.words = self.pg.get_text('words')
        self.layout_text = layout_text if layout_text is not None else self.pg.get_text('text')

    def assess_cell(self, row_label: str, col_label: str, n_query_cols: int = None) -> dict:
        """Compute zero-prior signals for a target (row_label, col_label)."""
        pt, r_idx, c_idx = locate_cell(self.tables, row_label, col_label)
        row_rect = _locate_row_rect(self.pg, row_label)
        line, line_vals = row_line(self.layout_text, row_label.split(' > ')[-1])

        expected_cols = (len(pt.row_headers[r_idx]) - 1) if (pt and r_idx is not None) else (n_query_cols or 1)
        coarse_few = (line is None) or (len(line_vals) < max(1, expected_cols))

        if pt is None or r_idx is None or c_idx is None:
            return {
                'coarse_few': coarse_few,
                'auto_hole': True,
                'auto_row_hole': True,
                'auto_glued': False,
                'auto_foot': False,
                'auto_unlined_multi': False,
                'r1_auto': True,
                'r1_auto_row': True,
                'reason': 'unmapped_row_or_col',
            }

        prow = pt.grid[r_idx]
        headers = pt.row_headers[r_idx]
        cell_txt = prow[c_idx].strip()
        vals = [x.strip() for x in prow[1:]]
        filled = [v for v in vals if v]
        is_tick = self.tick_flags[id(pt)]
        x_band = _col_x_band(self.pg, headers, c_idx, row_rect)

        # Signal 1: auto_hole (frozen cell-level) & auto_row_hole (row-level shift propagation when colspan drops)
        row_partial = (not is_tick) and (0 < len(filled) < len(vals))
        partial_hole = row_partial and (not cell_txt)
        dropped_row_val = (not filled) and bool(line_vals)
        dropped_cell_glyph = False
        if not cell_txt and row_rect is not None and x_band is not None:
            mid_y = (row_rect.y0 + row_rect.y1) / 2
            dropped_cell_glyph = any(
                abs((w[1] + w[3]) / 2 - mid_y) <= 6 and x_band[0] + 4 < (w[0] + w[2]) / 2 < x_band[1] - 4
                for w in self.words
            )
        auto_hole = partial_hole or dropped_row_val or dropped_cell_glyph

        # Signal 2: auto_glued
        has_garbled = (
            '\ufffd' in cell_txt
            or '\ufffd' in prow[0]
            or bool(GARBLED_COLLISION_RE.search(cell_txt))
        )
        multi_glued = _multi_rows_glued(prow, self.left_lines, self.right_ys)
        auto_glued = has_garbled or multi_glued

        # Signal 3: auto_foot
        bad_amt = bool(BAD_COMMA_AMT_RE.search(cell_txt))
        pdf_sup = False
        if row_rect is not None:
            mid_y = (row_rect.y0 + row_rect.y1) / 2
            pdf_sup = any(
                abs((b[1] + b[3]) / 2 - mid_y) < 8 and b[0] > row_rect.x1 + 10
                for b in self.sups
            )
        auto_foot = bad_amt or pdf_sup

        # Signal 4: auto_unlined_multi
        hdr_txt = headers[c_idx]
        collapsed_hdr = (
            pt.kind == 'pipe'
            and len(headers) >= 3
            and (':' in hdr_txt or bool(VALUE_TOKEN.search(hdr_txt)))
        )
        multi_horiz = False
        if pt.kind == 'pipe' and row_rect is not None and x_band is not None:
            mid_y = (row_rect.y0 + row_rect.y1) / 2
            in_band = [
                w for w in self.words
                if abs((w[1] + w[3]) / 2 - mid_y) <= 5
                and x_band[0] <= (w[0] + w[2]) / 2 <= x_band[1]
                and VALUE_TOKEN.search(w[4])
            ]
            multi_horiz = len(in_band) >= 2 and (max(w[0] for w in in_band) - min(w[2] for w in in_band) > 35)
        auto_unlined_multi = collapsed_hdr or multi_horiz

        r1_auto = auto_hole or auto_glued or auto_foot or auto_unlined_multi
        r1_auto_row = r1_auto or row_partial
        reasons = [
            name for name, flag in (
                ('auto_hole', auto_hole),
                ('auto_row_shift', row_partial and not auto_hole),
                ('auto_glued', auto_glued),
                ('auto_foot', auto_foot),
                ('auto_unlined_multi', auto_unlined_multi),
            )
            if flag
        ]
        return {
            'coarse_few': coarse_few,
            'auto_hole': auto_hole,
            'auto_row_hole': row_partial,
            'auto_glued': auto_glued,
            'auto_foot': auto_foot,
            'auto_unlined_multi': auto_unlined_multi,
            'r1_auto': r1_auto,
            'r1_auto_row': r1_auto_row,
            'reason': '+'.join(reasons) if reasons else 'ok',
        }
