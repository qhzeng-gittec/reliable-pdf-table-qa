"""Experiment 5, step 1: offline risk signals for selective answering (no model calls).

Parser fixed to MinerU standard, expanded Markdown (exp4). For every gold cell and every saved exp4 reading
(weak x3, strong x1) we know whether the reader was right. For each cell we compute risk signals, then measure how
well each signal, and OR-combinations of them, separate wrong answers from right ones (selective prediction).

Signals (all generic: no rule names a table, row or value of this document):
  answer-independent (computable before any model call):
    A   few_values    the row's line in the pdfplumber text layer has fewer value tokens than the table has columns
    A2  span_print    PDF geometry (structure_audit segments): the value printed in this row/column band spans
                      several columns or the band holds several entries
    B*  parse         MinerU's parsed table: target cell empty (B_empty), row partly empty (B_partial),
                      row label also contains another row's label (B_glued), column count differs from the
                      table header (B_cols), row not found in the parse (B_norow), cell spans several cells (B_span)
    C   no_row_pdf    the row label cannot be found in the PDF text layer (pdfplumber text)
    H   footnote      a superscript glyph directly follows a digit in this row/column band (H_foot);
                      the parsed table has more than 100 cells (H_big)
  answer-dependent:
    D   not_printed   an amount in the answer is not printed on the page
    E   geometry      the value printed under this column in this row disagrees with the answer (E_col);
                      answer empty although the row has values (E_empty)  [exp1_ledger.cell_fails]
    F   consistency   the weak reader's 3 readings disagree (F_rep, weak only);
                      the same reader on pdfplumber text gives a different value (F_cross)
    G   self_report   the answer is (unknown) / missing

Output: exp5_out/cells.json (one record per gold cell x reading) and exp5_out/summary.json; tables in
exp5_out/results.md.
Run: python exp5_signals.py
"""
import itertools
from collections import Counter, defaultdict

import fitz
from bs4 import BeautifulSoup

from common import *
from pdf_verify import row_line, VALUE_TOKEN, amount_on, _find, label_key_full, cell_fails
from exp4_read import html_table_grid

PARSED = ROOT / 'exp4_parse_out' / 'mineru_standard'
RUNS = ROOT / 'exp4_runs'
METHOD = 'mineru_standard__md_expanded'
CROSS = 'plumber_text'
OUT = ROOT / 'exp5_out'
DETECTED = {d['pdf_page']: d for d in read_json(ROOT / 'geometry/detected.json')}
EMPTY = ('', '(blank)', '(unknown)', '(missing)')
_PDF = fitz.open(PDF)


def key(s):
    s = re.sub(r'<sup>.*?</sup>', '', str(s or ''))
    return label_key_full(s)


def leaf(row):
    return row.split(' > ')[-1]


def col_leaf(col):
    return re.sub(r'^Charge / ', '', col)


# ---------------------------------------------------------------- parsed tables (HTML and Markdown pipe tables)

def parse_tables(page):
    """All tables of the MinerU page as grids of dicts {text, span} (span = part of a merged cell)."""
    text = (PARSED / f'p{page:03}.md').read_text(encoding='utf-8')
    out = []
    for t in BeautifulSoup(text, 'html.parser').find_all('table'):
        grid = html_table_grid(t)
        # span flag: a cell whose text is shared with a neighbour through rowspan/colspan
        g2 = []
        raw = _span_map(t)
        for r, row in enumerate(grid):
            g2.append([{'text': txt, 'span': raw.get((r, c), False)} for c, (txt, _) in enumerate(row)])
        out.append(g2)
    block = []
    for line in text.splitlines() + ['']:
        if line.lstrip().startswith('|'):
            block.append(line)
            continue
        if len(block) >= 2:
            rows = [[x.strip() for x in l.strip().strip('|').split('|')] for l in block]
            rows = [r for r in rows if not all(re.fullmatch(r':?-+:?', x) for x in r)]
            out.append([[{'text': x, 'span': False} for x in r] for r in rows])
        block = []
    return out


def _span_map(table):
    occ = {}
    m = {}
    for r, tr in enumerate(table.find_all('tr')):
        c = 0
        for cell in tr.find_all(['td', 'th']):
            while (r, c) in occ:
                c += 1
            rs, cs = int(cell.get('rowspan', 1) or 1), int(cell.get('colspan', 1) or 1)
            for i in range(rs):
                for j in range(cs):
                    occ[(r + i, c + j)] = 1
                    m[(r + i, c + j)] = rs * cs > 1
            c += cs
    return m


def match_rows(g, grid):
    """Monotone greedy alignment of gold rows to parsed rows by row-label containment. Returns {gold_row: index}."""
    labels = [key(r[0]['text']) if r else '' for r in grid]
    out, last = {}, -1
    for row in g['rows']:
        k = key(leaf(row))[:40]
        if len(k) < 3:
            continue
        # look below the previous match first; then allow the previous parsed row itself (several labels glued
        # into one parsed row); a label with a footnote digit glued in is found by its first 15 characters
        hit = None
        for start in (last + 1, max(last, 0)):
            for kk in (k, k[:15]):
                hit = next((i for i in range(start, len(grid)) if kk in labels[i]), None)
                if hit is not None:
                    break
            if hit is not None:
                break
        if hit is not None:
            out[row] = hit
            last = hit
    return out


def parse_view(g):
    """Pick the parsed table that holds most of the gold rows; return per-cell parse features."""
    best = None
    for grid in parse_tables(g['page']):
        rows = match_rows(g, grid)
        if best is None or len(rows) > len(best[1]):
            best = (grid, rows)
    feats = {}
    grid, rows = best if best else ([], {})
    ncols = max((len(r) for r in grid), default=0) - 1
    nbody = len(set(rows.values()))
    leaves = [key(leaf(r))[:40] for r in g['rows']]
    for c in g['cells']:
        f = {'B_norow': c['row'] not in rows, 'B_cols': ncols != len(g['columns']),
             'H_big': ncols * max(nbody, 1) > 100, 'B_empty': False, 'B_partial': False, 'B_glued': False,
             'B_span': False}
        if not f['B_norow']:
            prow = grid[rows[c['row']]]
            label = key(prow[0]['text'])
            own = key(leaf(c['row']))[:40]
            f['B_glued'] = any(l and l != own and len(l) >= 6 and l in label and l not in own for l in leaves)
            vals = [x['text'].strip() for x in prow[1:]]
            filled = [v for v in vals if v]
            f['B_partial'] = 0 < len(filled) < len(vals)
            j = g['columns'].index(c['column'])
            if not f['B_cols'] and j + 1 < len(prow):
                f['B_empty'] = not prow[j + 1]['text'].strip()
                f['B_span'] = prow[j + 1]['span']
            else:   # columns cannot be aligned by position: the cell is empty only if the whole row is
                f['B_empty'] = not filled
        feats[(c['row'], c['column'])] = f
    return feats


# ---------------------------------------------------------------- PDF text layer and geometry

def header_block(page, y):
    blocks = DETECTED.get(page, {}).get('detected_headers', [])
    for b in blocks:
        if b['bottom'] - 2 <= y <= b['body_bottom'] + 2:
            return b
    return None


def locate_rows(g):
    """y-extent of each gold row label on the page (monotone: each row at or below the previous one)."""
    pg = _PDF[g['page'] - 1]
    out, prev = {}, 0
    for row in g['rows']:
        rects = sorted(_find(pg, leaf(row)), key=lambda r: r.y0)
        hit = next((r for r in rects if r.y0 >= prev - 1), None)
        if hit:
            out[row] = hit
            prev = hit.y0
    return out


def superscripts(pg):
    """(x0, y0, x1, y1) of superscript spans that directly follow a digit on the same line."""
    # the superscript is often a separate line/block in the PDF, so compare all spans of the page pairwise
    spans = [s for b in pg.get_text('dict')['blocks'] for l in b.get('lines', []) for s in l['spans'] if s['text'].strip()]
    out = []
    for s in spans:
        if not re.match(r'\d', s['text'].strip()):
            continue
        for a in spans:
            small = s['size'] < 0.85 * a['size'] or s['flags'] & 1
            touching = -0.5 < s['bbox'][0] - a['bbox'][2] < 1.5
            overlap = min(s['bbox'][3], a['bbox'][3]) - max(s['bbox'][1], a['bbox'][1]) > 0
            if small and touching and overlap and re.search(r'\d\s*$', a['text']):
                out.append(s['bbox'])
                break
    return out


def pdf_view(g):
    pg = _PDF[g['page'] - 1]
    text = page_text(g['page'])
    ys = locate_rows(g)
    sups = superscripts(pg)
    feats = {}
    for c in g['cells']:
        line, vals = row_line(text, leaf(c['row']))
        f = {'C_norow': line is None, 'A_few': line is not None and len(vals) < len(g['columns']),
             'A2_span': False, 'A2_multi': False, 'H_foot': False}
        rect = ys.get(c['row'])
        block = header_block(g['page'], (rect.y0 + rect.y1) / 2) if rect else None
        if rect and block:
            cols = {norm_key(x['label']): x for x in block['columns']}
            col = cols.get(norm_key(col_leaf(c['column'])))
            if col is None:   # registered marks etc. in the printed header
                col = next((x for k, x in cols.items() if k.startswith(norm_key(col_leaf(c['column']))[:20])), None)
            mid = (rect.y0 + rect.y1) / 2
            if col:
                for s in block['segments']:
                    x0, y0, x1, y1 = s['bbox']
                    if y0 - 2 <= mid <= y1 + 2 and x0 < (col['x0'] + col['x1']) / 2 < x1:
                        f['A2_span'] |= s['status'] == 'cross_column_candidate'
                        f['A2_multi'] |= s['status'] == 'unresolved_multiple_entries'
            # row level: a merged value with a glued footnote is read into every column it spans
            f['H_foot'] = any(abs((b[1] + b[3]) / 2 - mid) < 8 and b[0] > block['columns'][0]['x0'] - 2 for b in sups)
        elif line is not None:   # no geometry: row-level footnote check on the text layer
            f['H_foot'] = bool(re.search(r'(?:HK|US)\$\s?\d[\d,]*\d,\d(?!\d)', line))
        feats[(c['row'], c['column'])] = f
    return feats


# ---------------------------------------------------------------- readings

def readings(method, tid, config):
    out = []
    for d in sorted((RUNS / method).glob(f'{tid}_{config}*')):
        if (d / 'score.json').exists():
            out.append((d.name, read_json(d / 'score.json'), read_json(d / 'final_grid.json')))
    return out


def build():
    gold = read_json(ROOT / 'gold.json')
    records = []
    for tid, g in gold.items():
        pv, dv = parse_view(g), pdf_view(g)
        for config in ('weak', 'strong'):
            runs = readings(METHOD, tid, config)
            cross = {n.replace(f'{tid}_{config}', ''): s for n, s, _ in readings(CROSS, tid, config)}
            preds = defaultdict(list)
            for _, s, _ in runs:
                for x in s:
                    preds[(x['row'], x['column'])].append(x['pred'])
            for name, s, grid in runs:
                rep = name.replace(f'{tid}_{config}', '')
                fails = {}
                for row, col, v, reason in cell_fails(grid, g['page']):
                    fails[(norm_key(row), col)] = reason
                xs = {(x['row'], x['column']): x for x in cross.get(rep, [])}
                for x in s:
                    k = (x['row'], x['column'])
                    reason = fails.get((norm_key(x['row']), x['column']), '')
                    other = xs.get(k)
                    ps = preds[k]
                    sig = dict(pv[k], **dv[k])
                    sig.update(
                        D_notprinted='is not printed' in reason,
                        E_col='value printed within column' in reason,
                        E_empty='left this cell empty' in reason,
                        F_rep=config == 'weak' and len(ps) > 1 and any(not same_value(p, ps[0]) for p in ps),
                        F_cross=other is not None and not same_value(other['pred'], x['pred']),
                        G_unknown=norm_value(x['pred']) in ('(unknown)', '(missing)'),
                    )
                    records.append({'table': tid, 'config': config, 'run': name, 'row': x['row'], 'column': x['column'],
                                    'gold': x['gold'], 'pred': x['pred'], 'correct': x['correct'],
                                    # wrong only by whitespace/line breaks: a grading artefact, not a reading error
                                    'artefact': not x['correct'] and re.sub(r'\s', '', x['pred']) == re.sub(r'\s', '', x['gold']),
                                    'signals': {a: bool(b) for a, b in sig.items()}})
    return records


# ---------------------------------------------------------------- evaluation

SIGNALS = ['A_few', 'A2_span', 'A2_multi', 'B_empty', 'B_partial', 'B_glued', 'B_cols', 'B_norow', 'B_span',
           'C_norow', 'H_foot', 'H_big', 'D_notprinted', 'E_col', 'E_empty', 'F_rep', 'F_cross', 'G_unknown']
PRE = ['A_few', 'A2_span', 'A2_multi', 'B_empty', 'B_partial', 'B_glued', 'B_cols', 'B_norow', 'B_span', 'C_norow',
       'H_foot', 'H_big']


def evaluate(recs, rule):
    n = len(recs)
    flagged = [r for r in recs if any(r['signals'][s] for s in rule)]
    kept = [r for r in recs if not any(r['signals'][s] for s in rule)]
    wrong = [r for r in recs if not r['correct']]
    right = n - len(wrong)
    return {'n': n, 'coverage': len(kept) / n if n else 0,
            'sel_acc': sum(r['correct'] for r in kept) / len(kept) if kept else 1.0,
            'kept_errors': sum(not r['correct'] for r in kept),
            'err_recall': sum(not r['correct'] for r in flagged) / len(wrong) if wrong else 1.0,
            'false_reject': sum(r['correct'] for r in flagged) / right if right else 0}


def frontier(recs, pool, max_size=4):
    """Pareto set over OR-combinations of up to max_size signals: max coverage for each count of kept errors."""
    best = {}
    for k in range(0, max_size + 1):
        for rule in itertools.combinations(pool, k):
            e = evaluate(recs, rule)
            ke = e['kept_errors']
            if ke not in best or e['coverage'] > best[ke][1]['coverage'] + 1e-12:
                best[ke] = (rule, e)
    out, cov = [], -1
    for ke in sorted(best):
        rule, e = best[ke]
        if e['coverage'] > cov:
            out.append({'rule': list(rule), **e})
            cov = e['coverage']
    return out


def pct(x):
    return f'{100 * x:.1f}%'


def report(recs):
    groups = {'weak': [r for r in recs if r['config'] == 'weak'], 'strong': [r for r in recs if r['config'] == 'strong']}
    summary = {'signals': {}, 'frontier': {}, 'rules': {}}
    md = ['# 实验 5 第 1 步：风险信号离线分析（自动生成，`python exp5_signals.py`）', '',
          f'解析：MinerU standard · 展开式 Markdown。弱模型 3 次读表 × 710 格 = {len(groups["weak"])} 个回答；'
          f'强模型 1 次 × 710 格 = {len(groups["strong"])} 个回答。', '']
    for cfg, rs in groups.items():
        base = evaluate(rs, [])
        md += [f'## {cfg}：总是回答 = 覆盖率 100%，准确率 {pct(base["sel_acc"])}（{base["n"] - round(base["sel_acc"] * base["n"])} 个错）', '',
               '| 信号 | 标记的格子 | 抓到的错误（召回率） | 误拒率 | 拒答后覆盖率 | 拒答后准确率 |',
               '|---|---:|---:|---:|---:|---:|']
        errs = sum(not r['correct'] for r in rs)
        for s in SIGNALS:
            e = evaluate(rs, [s])
            nflag = sum(r['signals'][s] for r in rs)
            caught = errs - e['kept_errors']
            summary['signals'].setdefault(cfg, {})[s] = e
            md.append(f'| {s} | {nflag} | {caught}/{errs} ({pct(e["err_recall"])}) | {pct(e["false_reject"])} | '
                      f'{pct(e["coverage"])} | {pct(e["sel_acc"])} |')
        md.append('')
        for label, pool in (('只用答题前的信号', PRE), ('全部信号', SIGNALS)):
            pool = [s for s in pool if any(r['signals'][s] for r in rs)]
            fr = frontier(rs, pool)
            summary['frontier'].setdefault(cfg, {})[label] = fr
            md += [f'**{label}：最多 4 个信号的“或”组合，帕累托前沿**', '',
                   '| 规则（任一触发即拒答） | 覆盖率 | 回答的准确率 | 漏掉的错误 | 误拒率 |', '|---|---:|---:|---:|---:|']
            for e in fr:
                md.append(f'| {" ∨ ".join(e["rule"]) or "（总是回答）"} | {pct(e["coverage"])} | {pct(e["sel_acc"])} | '
                          f'{e["kept_errors"]} | {pct(e["false_reject"])} |')
            md.append('')
    # the same candidate rules evaluated on both configurations
    cands = {}
    for cfg in groups:
        for label in summary['frontier'][cfg]:
            for e in summary['frontier'][cfg][label]:
                cands[tuple(e['rule'])] = 1
    md += ['## 候选规则在两种读表模型上的表现', '', '| 规则 | 弱：覆盖率 | 弱：准确率 | 强：覆盖率 | 强：准确率 |',
           '|---|---:|---:|---:|---:|']
    for rule in cands:
        w, s = evaluate(groups['weak'], rule), evaluate(groups['strong'], rule)
        summary['rules'][' | '.join(rule)] = {'weak': w, 'strong': s}
        md.append(f'| {" ∨ ".join(rule) or "（总是回答）"} | {pct(w["coverage"])} | {pct(w["sel_acc"])} | '
                  f'{pct(s["coverage"])} | {pct(s["sel_acc"])} |')
    md.append('')
    # named rules, one rule for both readers; and a sensitivity check for grading artefacts
    adj = [dict(r, correct=True) if r['artefact'] else r for r in recs]
    md += ['## 推荐规则（两种读表模型用同一条规则）', '',
           '“调整后”：把只差空白/换行的评分假错（T06 保险箱一行，答案与标准答案只差一个换行）算作答对。', '',
           '| 规则 | 需要额外读表 | 弱：覆盖率 | 弱：准确率 | 弱：漏掉的错 | 弱：准确率（调整后） | 强：覆盖率 | 强：准确率 | 强：漏掉的错 |',
           '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for name, rule, extra in RECOMMENDED:
        w, wa = evaluate(groups['weak'], rule), evaluate([r for r in adj if r['config'] == 'weak'], rule)
        s = evaluate(groups['strong'], rule)
        summary['rules'][name] = {'rule': rule, 'weak': w, 'weak_adjusted': wa, 'strong': s}
        md.append(f'| {name}：{" ∨ ".join(rule)} | {extra} | {pct(w["coverage"])} | {pct(w["sel_acc"])} | '
                  f'{w["kept_errors"]} | {pct(wa["sel_acc"])} | {pct(s["coverage"])} | {pct(s["sel_acc"])} | {s["kept_errors"]} |')
    md.append('')
    name, rule, _ = RECOMMENDED[0]
    md += [f'**{name} 按表拆分（弱模型 3 次合计）**', '', '| 表 | 格数 | 拒答格数 | 拒答的格子里答错的 | 回答的格子里答错的 |',
           '|---|---:|---:|---:|---:|']
    for tid in sorted({r['table'] for r in recs}):
        rs = [r for r in groups['weak'] if r['table'] == tid]
        fl = [r for r in rs if any(r['signals'][x] for x in rule)]
        kept = [r for r in rs if r not in fl]
        md.append(f'| {tid} | {len(rs) // 3} | {len(fl) // 3} | {sum(not r["correct"] for r in fl)} | '
                  f'{sum(not r["correct"] for r in kept)} |')
    md.append('')
    return summary, md


# name, rule, extra model calls needed at answer time
RECOMMENDED = [
    ('R1 仅解析信号', ['B_empty', 'B_glued', 'H_foot', 'A2_multi'], '无'),
    ('R0 最简', ['B_empty'], '无'),
    ('R2 解析信号 + 交叉读表', ['B_empty', 'B_glued', 'H_foot', 'A2_multi', 'F_cross'], '用 pdfplumber 文字再读一次'),
]


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    recs = build()
    write_json(OUT / 'cells.json', recs)
    summary, md = report(recs)
    write_json(OUT / 'summary.json', summary)
    (OUT / 'results.md').write_text('\n'.join(md), encoding='utf-8')
    print('\n'.join(md))
