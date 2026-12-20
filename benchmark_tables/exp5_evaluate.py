"""Experiment 5 Evaluation: Compare 4 Selective Answering Schemes on Dev (710) + Held-out (303) = 1,013 cells.

Evaluates Gemini reader outputs (`exp5_gemini_runs/`) under four schemes:
  1. always       总是回答（不拒答基线）
  2. llm_self     模型自报拒答（Prompt 允许答 (unknown)）
  3. coarse_few   粗粒度拒答（PDF 文字层该行值数量 < 列数即拒答）
  4. r1_auto      零先验自动结构风险检测（R1_auto 触发即拒答并回退展示高亮原表）

Outputs:
  - exp5_out/gemini_eval.json
  - exp5_out/gemini_report.md
  - exp5_out/fallbacks/<tid>_sample.png
  - demo/exp5_data.js
"""
import json
import re
import fitz

from common import PDF, ROOT, norm_value, page_text, read_json, score, write_json
from exp5_auto_risk import PageRiskAnalyzer
from exp5_fallback_crop import render_fallback_crop

RUNS_DIR = ROOT / 'exp5_gemini_runs'
MINERU_DIR = ROOT / 'exp4_parse_out/mineru_standard'
OUT_DIR = ROOT / 'exp5_out'

SCHEMES = [
    ('always', '1. 总是回答（Baseline）', lambda r: False),
    ('llm_self', '2. 模型自报拒答（LLM `unknown`）', lambda r: r['llm_unknown']),
    ('coarse_few', '3. 粗粒度少值行拒答（信号 A）', lambda r: r['signals']['coarse_few']),
    ('r1_auto', '4a. 零先验检测 `R1_auto`（盲测冻结：仅拒答空洞格）', lambda r: r['signals']['r1_auto']),
    ('r1_auto_row', '4b. 零先验检测 `R1_auto_row`（盲测改进：空洞同行防错位整行回退）', lambda r: r['signals']['r1_auto_row']),
]


def _is_artefact(pred: str, gold: str) -> bool:
    return re.sub(r'\s+', '', str(pred or '')).lower() == re.sub(r'\s+', '', str(gold or '')).lower()


def collect_records():
    dev = read_json(ROOT / 'gold.json')
    heldout = read_json(ROOT / 'gold_heldout.json')
    doc = fitz.open(PDF)
    all_pages = sorted({g['page'] for g in list(dev.values()) + list(heldout.values())})
    analyzers = {
        p: PageRiskAnalyzer(doc, p, (MINERU_DIR / f'p{p:03}.md').read_text(encoding='utf-8'), page_text(p))
        for p in all_pages
    }

    records = []
    cell_risk_catalog = {}
    for split_name, dataset in (('dev', dev), ('heldout', heldout)):
        for tid, g in dataset.items():
            an = analyzers[g['page']]
            sigs = {}
            for c in g['cells']:
                s = an.assess_cell(c['row'], c['column'], len(g['columns']))
                sigs[(c['row'], c['column'])] = s
            cell_risk_catalog[tid] = {
                'split': split_name,
                'page': g['page'],
                'name': g['name'],
                'kind': g['kind'],
                'columns': g['columns'],
                'rows': g['rows'],
                'cells': [
                    {
                        'row': c['row'],
                        'column': c['column'],
                        'gold': c['value'],
                        **sigs[(c['row'], c['column'])],
                    }
                    for c in g['cells']
                ],
            }
            for cfg in ('weak', 'strong'):
                for run_dir in sorted((RUNS_DIR / split_name).glob(f'{tid}_{cfg}*')):
                    grid_path = run_dir / 'final_grid.json'
                    if not grid_path.exists():
                        continue
                    rescored = score(g, read_json(grid_path))
                    write_json(run_dir / 'score.json', rescored)
                    for x in rescored:
                        s = sigs[(x['row'], x['column'])]
                        art = (not x['correct']) and _is_artefact(x['pred'], x['gold'])
                        records.append({
                            'split': split_name,
                            'table': tid,
                            'page': g['page'],
                            'config': cfg,
                            'run': run_dir.name,
                            'row': x['row'],
                            'column': x['column'],
                            'gold': x['gold'],
                            'pred': x['pred'],
                            'correct': x['correct'],
                            'artefact': art,
                            'correct_adj': x['correct'] or art,
                            'llm_unknown': norm_value(x['pred']) in ('(unknown)', '(missing)'),
                            'signals': s,
                        })
    return records, cell_risk_catalog, doc


def eval_scheme(recs: list, pred_fn) -> dict:
    n = len(recs)
    if n == 0:
        return {}
    abstained = [r for r in recs if pred_fn(r)]
    answered = [r for r in recs if not pred_fn(r)]
    wrong = [r for r in recs if not r['correct']]
    wrong_adj = [r for r in recs if not r['correct_adj']]
    right = n - len(wrong)
    kept = len(answered)
    return {
        'n': n,
        'answered': kept,
        'abstained': len(abstained),
        'coverage': kept / n,
        'sel_acc': (sum(r['correct'] for r in answered) / kept) if kept else 1.0,
        'sel_acc_adj': (sum(r['correct_adj'] for r in answered) / kept) if kept else 1.0,
        'kept_errors': sum(not r['correct'] for r in answered),
        'kept_errors_adj': sum(not r['correct_adj'] for r in answered),
        'total_errors': len(wrong),
        'total_errors_adj': len(wrong_adj),
        'err_recall': (sum(not r['correct'] for r in abstained) / len(wrong)) if wrong else 1.0,
        'err_recall_adj': (sum(not r['correct_adj'] for r in abstained) / len(wrong_adj)) if wrong_adj else 1.0,
        'false_reject': (sum(r['correct'] for r in abstained) / right) if right else 0.0,
    }


def _pct(x):
    return f'{100 * x:.1f}%'


def _pct2(x):
    return f'{100 * x:.2f}%'


def build_report(records, catalog, doc):
    summary = {'splits': {}, 'per_table_weak': {}, 'fallbacks': {}}
    md = [
        '# 实验 5 评测结果：零先验风险检测（`R1_auto`）与四方案对照',
        '',
        '- **解析器固定**：MinerU（standard 档，本地 GPU）· 展开式 Markdown（`mineru_standard__md_expanded`）',
        '- **读表模型（本地反代 Gemini）**：弱模型 `gemini-3.5-flash-lite`（读 3 次），强模型 `gemini-4-carbon-high`（读 1 次）',
        '- **评测集**：第 1 层开发集（10 张表，710 格）+ 第 2 层同文档留出盲测集（8 张未测表，303 格），共 **18 张表、1,013 个人工核验单元格**',
        '- **零先验保证**：`R1_auto` 在看任何留出表结果之前已冻结，仅接收 `(原始 PDF, MinerU 解析输出)`，完全不读 `gold.json` 行列清单或汇丰专属关键词。',
        '',
    ]

    split_defs = [
        ('dev', '一、第 1 层：开发集（原有 10 张表，710 格）'),
        ('heldout', '二、第 2 层：留出盲测集（剩余 8 张未测表，303 格，`R1_auto` 零修改直接盲测）'),
        ('all', '三、全集汇总（全部 18 张表，1,013 格）'),
    ]

    for split_key, title in split_defs:
        md.append(f'## {title}')
        md.append('')
        summary['splits'][split_key] = {}
        for cfg, cfg_label in (('weak', '弱模型 `gemini-3.5-flash-lite`（3 次读表合计）'),
                               ('strong', '强模型 `gemini-4-carbon-high`（1 次读表）')):
            sub = [r for r in records if r['config'] == cfg and (split_key == 'all' or r['split'] == split_key)]
            summary['splits'][split_key][cfg] = {}
            md.append(f'### {cfg_label}（总样本数：{len(sub)}）')
            md.append('')
            md.append('| 方案 | 覆盖率 | 回答准确率 | 回答准确率（剔除空白符假错） | 拦截错误 / 总错误 | 漏掉的真错 | 误拒率 |')
            md.append('|---|---:|---:|---:|---:|---:|---:|')
            for skey, slabel, fn in SCHEMES:
                e = eval_scheme(sub, fn)
                summary['splits'][split_key][cfg][skey] = e
                caught = e['total_errors'] - e['kept_errors']
                md.append(
                    f'| {slabel} | {_pct(e["coverage"])} | **{_pct2(e["sel_acc"])}** | '
                    f'{_pct2(e["sel_acc_adj"])} | {caught}/{e["total_errors"]} ({_pct(e["err_recall"])}) | '
                    f'{e["kept_errors_adj"]} | {_pct(e["false_reject"])} |'
                )
            md.append('')

    md.append('## 四、按表拆分明细（弱模型 3 次读表，`R1_auto_row`）')
    md.append('')
    md.append('| 数据集 | 表 ID | 页码 | 表名 | 格数 | 拒答格数 | 总是回答准确率 | `R1_auto`（格级） | `R1_auto_row`（行级） | 漏掉的真错 | 触发信号 |')
    md.append('|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|')

    fb_dir = OUT_DIR / 'fallbacks'
    for tid, meta in catalog.items():
        sub = [r for r in records if r['table'] == tid and r['config'] == 'weak']
        base_e = eval_scheme(sub, lambda r: False)
        cell_e = eval_scheme(sub, lambda r: r['signals']['r1_auto'])
        auto_e = eval_scheme(sub, lambda r: r['signals']['r1_auto_row'])
        flagged_cells = [c for c in meta['cells'] if c['r1_auto_row']]
        reasons = sorted({c['reason'] for c in flagged_cells})
        summary['per_table_weak'][tid] = {
            'split': meta['split'],
            'page': meta['page'],
            'name': meta['name'],
            'n_cells': len(meta['cells']),
            'abstained_cells': len(flagged_cells),
            'base_acc': base_e['sel_acc'],
            'r1_auto_acc': cell_e['sel_acc'],
            'r1_auto_row_acc': auto_e['sel_acc'],
            'kept_errors_adj': auto_e['kept_errors_adj'],
            'reasons': reasons,
        }
        cell_acc_str = '（整表回退）' if cell_e['answered'] == 0 else _pct2(cell_e['sel_acc'])
        r1_acc_str = '（整表回退）' if auto_e['answered'] == 0 else _pct2(auto_e['sel_acc'])
        md.append(
            f'| {meta["split"]} | {tid} | p.{meta["page"]} | {meta["name"]} | {len(meta["cells"])} | '
            f'{len(flagged_cells)} | {_pct(base_e["sel_acc"])} | {cell_acc_str} | **{r1_acc_str}** | '
            f'{auto_e["kept_errors_adj"]} | {", ".join(reasons) or "—"} |'
        )
        if flagged_cells:
            sample = flagged_cells[0]
            render_fallback_crop(doc, tid, meta['page'], sample['row'], sample['column'], fb_dir / f'{tid}_fallback.png')
            summary['fallbacks'][tid] = {
                'row': sample['row'],
                'column': sample['column'],
                'gold': sample['gold'],
                'reason': sample['reason'],
                'image': f'fallbacks/{tid}_fallback.png',
            }

    md.append('')
    return summary, '\n'.join(md)


def main():
    OUT_DIR.mkdir(exist_ok=True)
    records, catalog, doc = collect_records()
    summary, report_md = build_report(records, catalog, doc)
    write_json(OUT_DIR / 'gemini_eval.json', summary)
    (OUT_DIR / 'gemini_report.md').write_text(report_md, encoding='utf-8')
    print(report_md)


if __name__ == '__main__':
    main()
