"""Experiment 4: collect exp4_runs/<method>/<table>_<config>[#r<n>]/score.json into a results table.
Repetitions of the same method/table/reader are averaged; the total's min-max over repetitions is shown too
(a repetition counts toward min-max only when all 10 tables are present for it).
Error types (same definitions as the exp1 report), summed over repetitions and divided by the number of repetitions:
  col_shift  the predicted value is the gold value of another column in the same row
  row_shift  the predicted value is the gold value of the same column in another row
  unknown    "(unknown)", "(missing)" or blank where gold has a value
  wrong      anything else (misread or invented value)
Run: python exp4_summarize.py   -> exp4_results.json, prints Markdown tables
"""
import collections, sys
from common import *

RUNS = ROOT / 'exp4_runs'
TABLE_IDS = list(TABLES)
N_CELLS = 710


def classify(cells):
    by_row = collections.defaultdict(dict)
    by_col = collections.defaultdict(dict)
    for c in cells:
        by_row[c['row']][c['column']] = c['gold']
        by_col[c['column']][c['row']] = c['gold']
    kinds = collections.Counter()
    for c in cells:
        if c['correct']:
            continue
        p = norm_value(c['pred'])
        if c['unknown'] or p in ('(blank)', ''):
            kinds['unknown'] += 1
        elif any(same_value(c['pred'], v) for col, v in by_row[c['row']].items() if col != c['column']):
            kinds['col_shift'] += 1
        elif any(same_value(c['pred'], v) for row, v in by_col[c['column']].items() if row != c['row']):
            kinds['row_shift'] += 1
        else:
            kinds['wrong'] += 1
    return kinds


def tokens(run_dir):
    m = run_dir / 'metadata.json'
    if not m.exists():
        return 0
    return sum((u or {}).get('input_tokens', 0) for u in read_json(m).get('usage', []))


def collect():
    raw = {}   # config -> method -> rep -> tid -> (correct, total, errors, tokens)
    for mdir in sorted(RUNS.iterdir()):
        for sdir in sorted(mdir.iterdir()):
            if not (sdir / 'score.json').exists():
                continue
            tid, rest = sdir.name.split('_', 1)
            config, _, rep = rest.partition('#r')
            s = read_json(sdir / 'score.json')
            raw.setdefault(config, {}).setdefault(mdir.name, {}).setdefault(int(rep or 1), {})[tid] = (
                sum(x['correct'] for x in s), len(s), classify(s), tokens(sdir))
    res = {}
    for config, methods in raw.items():
        for m, reps in methods.items():
            tables = {}
            for t in TABLE_IDS:
                vals = [r[t] for r in reps.values() if t in r]
                if vals:
                    tables[t] = {'mean': sum(v[0] for v in vals) / len(vals), 'min': min(v[0] for v in vals),
                                 'max': max(v[0] for v in vals), 'total': vals[0][1], 'n': len(vals)}
            full = [sum(r[t][0] for t in TABLE_IDS) for r in reps.values() if all(t in r for t in TABLE_IDS)]
            errs = collections.Counter()
            for r in reps.values():
                for v in r.values():
                    errs.update(v[2])
            n_reps = max(len(reps), 1)
            res.setdefault(config, {})[m] = {
                'tables': tables, 'reps': len(reps), 'complete_reps': len(full),
                'total_mean': sum(v['mean'] for v in tables.values()),
                'total_cells': sum(v['total'] for v in tables.values()),
                'total_min': min(full) if full else None, 'total_max': max(full) if full else None,
                'errors_per_rep': {k: v / n_reps for k, v in errs.items()},
                'input_tokens_per_rep': sum(v[3] for r in reps.values() for v in r.values()) / n_reps}
    return res


def fmt(x):
    return f'{x:.0f}' if abs(x - round(x)) < 0.05 else f'{x:.1f}'


LABELS = {   # method -> (category, short description) for the combined report table
    # One tool can appear several times: "· 原始输出" is the tool's own output (tables as HTML with merged cells),
    # "· 展开式 Markdown" / "· 只写第一格的 Markdown" are the same output with its HTML tables converted (exp4_read.py).
    'plumber_text': ('纯文字', 'pdfplumber 纯文字（基线）'),
    'plumber_tables': ('规则抽表', 'pdfplumber extract_tables'),
    'pymupdf_tables': ('规则抽表', 'PyMuPDF find_tables'),
    'pymupdf4llm': ('规则抽表', 'pymupdf4llm'),
    'camelot_stream': ('规则抽表', 'Camelot stream'),
    'docling_md': ('版面模型', 'Docling · 自带 Markdown'),
    'docling_html': ('版面模型', 'Docling · 原始输出（HTML）'),
    'docling_html__md_expanded': ('版面模型', 'Docling · 展开式 Markdown'),
    'docling_html__md_first': ('版面模型', 'Docling · 只写第一格的 Markdown'),
    'marker_md': ('版面模型', 'Marker（fast 档）'),
    'mineru_flash': ('版面模型', 'MinerU（flash 档）'),
    'mineru_standard': ('版面模型+小 VLM', 'MinerU（standard 档）· 原始输出（HTML）'),
    'mineru_standard__md_expanded': ('版面模型+小 VLM', 'MinerU（standard 档）· 展开式 Markdown'),
    'paddle_html': ('OCR 表格识别', 'PP-StructureV3 · 原始输出（HTML）'),
    'paddle_html__md_expanded': ('OCR 表格识别', 'PP-StructureV3 · 展开式 Markdown'),
    'paddlevl_html': ('版面模型+小 VLM', 'PaddleOCR-VL · 原始输出（HTML）'),
    'paddlevl_html__md_expanded': ('版面模型+小 VLM', 'PaddleOCR-VL · 展开式 Markdown'),
    'vlm_strong_html': ('大 VLM', '强模型 VLM · 原始输出（HTML）'),
    'vlm_strong_html__md_expanded': ('大 VLM', '强模型 VLM · 展开式 Markdown'),
    'vlm_strong_html__md_first': ('大 VLM', '强模型 VLM · 只写第一格的 Markdown'),
    'vlm_weak_html': ('大 VLM', '弱模型 VLM · 原始输出（HTML）'),
    'vlm_weak_html__md_expanded': ('大 VLM', '弱模型 VLM · 展开式 Markdown'),
}


def combined(res):
    weak, strong = res.get('weak', {}), res.get('strong', {})
    print('\n### combined (weak = main reader, strong = reference)\n')
    print('| 解析方法 | 类别 | 弱模型读（3 次平均） | 3 次范围 | 强模型读（1 次） | 差距 | 弱：列错位 | 弱：留空 | 弱：其他错 |')
    print('|---|---|---:|---:|---:|---:|---:|---:|---:|')
    for m, r in sorted(weak.items(), key=lambda kv: -kv[1]['total_mean']):
        cat, desc = LABELS.get(m, ('', m))
        s = strong.get(m)
        sv = s['total_mean'] if s and s['total_cells'] == N_CELLS else None
        e = r['errors_per_rep']
        wp = 100 * r['total_mean'] / N_CELLS
        print(f'| {desc} (`{m}`) | {cat} | {fmt(r["total_mean"])} ({wp:.1f}%) | {r["total_min"]}–{r["total_max"]} | '
              + (f'{fmt(sv)} ({100 * sv / N_CELLS:.1f}%)' if sv is not None else '—') + ' | '
              + (f'{100 * (sv - r["total_mean"]) / N_CELLS:+.1f}' if sv is not None else '—') + ' | '
              f'{fmt(e.get("col_shift", 0) + e.get("row_shift", 0))} | {fmt(e.get("unknown", 0))} | {fmt(e.get("wrong", 0))} |')


if __name__ == '__main__':
    res = collect()
    write_json(ROOT / 'exp4_results.json', res)
    if '--combined' in sys.argv:
        combined(res)
        sys.exit()
    for config, methods in res.items():
        print(f'\n### reader = {config}\n')
        print('| method | reps | ' + ' | '.join(TABLE_IDS) + ' | total (mean) | min–max | col_shift | row_shift | unknown | wrong | input tokens |')
        print('|---|---:|' + '---:|' * (len(TABLE_IDS) + 7))
        for m, r in sorted(methods.items(), key=lambda kv: -kv[1]['total_mean']):
            cells = []
            for t in TABLE_IDS:
                v = r['tables'].get(t)
                cells.append('—' if not v else (str(v['total']) if v['min'] == v['total'] else f'**{fmt(v["mean"])}/{v["total"]}**'))
            e = r['errors_per_rep']
            mm = f'{r["total_min"]}–{r["total_max"]}' if r['total_min'] is not None else '—'
            print(f'| {m} | {r["reps"]} | ' + ' | '.join(cells) +
                  f' | {fmt(r["total_mean"])}/{r["total_cells"]} ({100 * r["total_mean"] / max(r["total_cells"], 1):.1f}%) | {mm} | '
                  f'{fmt(e.get("col_shift", 0))} | {fmt(e.get("row_shift", 0))} | {fmt(e.get("unknown", 0))} | {fmt(e.get("wrong", 0))} | '
                  f'{r["input_tokens_per_rep"] / 1000:.0f}k |')
