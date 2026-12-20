"""PDF text-layer and column-geometry verification helpers for selective answering."""
import re
import fitz

from common import PDF, amounts, norm_key, norm_value, page_text, same_value

VALUE_TOKEN = re.compile(
    r'(?:HK|US)\$\s?[\d,]+(?:\.\d+)?|RMB\s?[\d,]+|\d+(?:\.\d+)?%|Waived|N/A|Not applicable|Nil|No charge|Free',
    re.I,
)
_DOC = None


def _pdf_page(page_no):
    global _DOC
    if _DOC is None:
        _DOC = fitz.open(PDF)
    return _DOC[page_no - 1]


def squash(s):
    return re.sub(r'\s+', '', str(s or '').lower())


def label_key_full(s):
    return re.sub(r'[^a-z0-9$]', '', str(s or '').lower())


def label_key(s):
    return label_key_full(s)[:30]


def amount_on(value, text):
    """Check whether all monetary/percentage amounts in `value` occur in `text`."""
    am = [squash(a).rstrip(',.') for a in amounts(value)]
    if not am:
        return (
            norm_value(value) in ('waived', 'n/a', 'nil', 'no charge', 'free', 'not applicable')
            or squash(value) in squash(text)
        )
    return all(a in squash(text) for a in am)


def row_line(text, row):
    """Return (printed_line, value_tokens) for a row label in layout-extracted page text."""
    lines = text.splitlines()
    key = label_key(row)
    if not key:
        return None, []
    for i, line in enumerate(lines):
        if key not in label_key_full(line):
            continue
        vals = VALUE_TOKEN.findall(line)
        if not vals and i + 1 < len(lines):
            return line + '\n' + lines[i + 1], VALUE_TOKEN.findall(lines[i + 1])
        return line, vals
    return None, []


def _find(pg, phrase):
    """Find bounding boxes of `phrase` on a PyMuPDF page, backing off trailing words if wrapped."""
    words = [w for w in str(phrase or '').split() if re.search(r'[A-Za-z0-9]', w)]
    while words and len(' '.join(words)) >= 4:
        rects = pg.search_for(' '.join(words))
        if rects:
            return rects
        if len(words) == 1:
            break
        words = words[:-1]
    return []


def _agrees(printed, ans):
    if same_value(printed, ans) or (amounts(printed) and amounts(printed) == amounts(ans)):
        return True
    p = squash(norm_value(printed))
    q = squash(norm_value(ans))
    return bool(p) and bool(q) and (p in q or q in p)


def _group_phrases(words):
    phrases, cur = [], []
    for w in words:
        if cur and (w[0] - cur[-1][2] > 5 or abs(w[1] - cur[-1][1]) > 2):
            phrases.append(cur)
            cur = []
        cur.append(w)
    if cur:
        phrases.append(cur)
    return phrases


def _alignment_at(pg, row_rect, entry):
    heads = {}
    for name in entry.get('row_values') or {}:
        rs = [r for r in _find(pg, name) if r.y1 <= row_rect.y0 + 1 and r.x0 > row_rect.x0]
        if rs:
            heads[name] = max(rs, key=lambda r: r.y0)
    col = entry.get('column')
    if col not in heads or len(heads) < 2:
        return False, None
    centres = sorted(((r.x0 + r.x1) / 2, n) for n, r in heads.items())
    idx = [n for _, n in centres].index(col)
    left = (centres[idx - 1][0] + centres[idx][0]) / 2 if idx > 0 else heads[col].x0 - 40
    right = (centres[idx][0] + centres[idx + 1][0]) / 2 if idx + 1 < len(centres) else heads[col].x1 + 40
    mid_y = (row_rect.y0 + row_rect.y1) / 2
    ws = sorted(
        [w for w in pg.get_text('words') if abs((w[1] + w[3]) / 2 - mid_y) <= 9 and w[0] > row_rect.x1],
        key=lambda w: (round((w[1] + w[3]) / 2), w[0]),
    )
    cands = []
    for ph in _group_phrases(ws):
        text = ' '.join(w[4] for w in ph)
        if VALUE_TOKEN.search(text) and min(ph[-1][2], right) - max(ph[0][0], left) > 0:
            cands.append((abs((ph[0][1] + ph[0][3]) / 2 - mid_y), text))
    if not cands:
        return False, None
    return True, min(cands)[1]


def column_alignment(entry):
    pg = _pdf_page(entry['pdf_page'])
    seen = []
    for row_rect in _find(pg, entry.get('row')):
        checkable, under = _alignment_at(pg, row_rect, entry)
        if not checkable or _agrees(under, entry.get('answer')):
            return None
        seen.append(under)
    if not seen:
        return None
    return (
        f'C7: in the printed page, the value printed in this row within the column "{entry.get("column")}" '
        f'is "{seen[0]}", not "{entry.get("answer")}".'
    )


def _short_col(col):
    return col.split(' / ')[-1]


def _leaf_row(row):
    return row.split(' > ')[-1]


def cell_fails(grid, page):
    """Return [(row, column, value, reason)] for cells that conflict with the PDF text/geometry layer."""
    text = page_text(page)
    out = []
    empty_tokens = ('(blank)', '(unknown)', '(missing)', '')
    for r in grid.get('rows', []):
        vals = r.get('values') or {}
        rv = {_short_col(c): v for c, v in vals.items()}
        names = [_short_col(c) for c in vals]
        ambiguous = len(set(names)) < len(names)
        filled = [v for v in vals.values() if norm_value(v) not in empty_tokens]
        for c, v in vals.items():
            if norm_value(v) in empty_tokens:
                if filled:
                    out.append((r.get('item'), c, v, 'this row has printed values but you left this cell empty'))
                continue
            if amounts(v) and not amount_on(v, text):
                out.append((r.get('item'), c, v, f'the amount in "{v}" is not printed on page {page}'))
                continue
            if ambiguous:
                continue
            msg = column_alignment({
                'pdf_page': page,
                'row': _leaf_row(r.get('item', '')),
                'row_values': rv,
                'column': _short_col(c),
                'answer': v,
            })
            if msg:
                printed = msg.split('is "', 1)[1].split('", not', 1)[0]
                out.append((r.get('item'), c, v, f'in this row, the value printed within column "{_short_col(c)}" is "{printed}"'))
    return out
