"""Experiment 4: read each parser's output with a fixed reader model and score it cell by cell against gold.json.

The reader prompt is exp1's TASK, unchanged, so `plumber_text` reproduces exp1's `text` condition.
The reader is told nothing about which parser produced the material, and sees no image.

Serialisation variants are derived from any parser that outputs HTML tables (suffix on the method name):
  <m>                 the parser's own output (HTML tables kept as HTML)
  <m>__md_expanded    every HTML table rewritten as a Markdown pipe table, a merged value repeated in each cell it spans
  <m>__md_first       the same, but a merged value written once in its first cell and the spanned cells left empty
                      (what a naive HTML -> Markdown converter does)

Run: python exp4_read.py <weak|strong> <method> [method ...] [--tables T06 T08] [--reps 3]
--reps N runs repetitions 1..N (repetition 1 is stored as <table>_<config>, later ones as <table>_<config>#r<n>);
existing answers are reused, so raising N only adds the missing repetitions.
"""
import concurrent.futures, sys
from bs4 import BeautifulSoup
from common import *

PARSED = ROOT / 'exp4_parse_out'
RUNS = ROOT / 'exp4_runs'


def html_table_grid(table):
    """Expand an HTML table to a full grid; each cell is (text, is_origin)."""
    grid = {}
    for r, tr in enumerate(table.find_all('tr')):
        c = 0
        for cell in tr.find_all(['td', 'th']):
            while (r, c) in grid:
                c += 1
            text = ' '.join(cell.get_text(' ').split())
            rs, cs = int(cell.get('rowspan', 1) or 1), int(cell.get('colspan', 1) or 1)
            for i in range(rs):
                for j in range(cs):
                    grid[(r + i, c + j)] = (text, i == 0 and j == 0)
            c += cs
    if not grid:
        return []
    nr, nc = max(k[0] for k in grid) + 1, max(k[1] for k in grid) + 1
    return [[grid.get((r, c), ('', True)) for c in range(nc)] for r in range(nr)]


def html_to_md(html, mode):
    soup = BeautifulSoup(html, 'html.parser')
    for table in soup.find_all('table'):
        rows = html_table_grid(table)
        cells = [[t if (mode == 'expanded' or origin) else '' for t, origin in row] for row in rows]
        cells = [[x.replace('|', '/') for x in row] for row in cells]
        md = ''
        if cells:
            md = '\n'.join(['| ' + ' | '.join(cells[0]) + ' |', '|' + '---|' * len(cells[0])] +
                           ['| ' + ' | '.join(row) + ' |' for row in cells[1:]])
        table.replace_with(soup.new_string('\n\n' + md + '\n\n'))
    return str(soup)


def material(method, page):
    base, _, variant = method.partition('__')
    text = (PARSED / base / f'p{page:03}.md').read_text(encoding='utf-8')
    # cosmetic clean-up that changes no content: drop <head>/<style> of full HTML documents and the column padding of
    # Markdown pipe tables (docling pads every cell to the column width)
    text = re.sub(r'<head>.*?</head>', '', text, flags=re.S)
    text = '\n'.join(re.sub(r' {2,}', ' ', l) if l.lstrip().startswith('|') else l for l in text.splitlines())
    if variant == 'md_expanded':
        text = html_to_md(text, 'expanded')
    elif variant == 'md_first':
        text = html_to_md(text, 'first')
    elif variant:
        raise ValueError(method)
    return text


def ask(g, method, config, out):
    prompt = TASK.format(name=g['name'], page=g['page'], sk=json.dumps(skeleton(g), ensure_ascii=False, indent=1))
    prompt += f'\n--- PDF PAGE {g["page"]}, PARSED CONTENT ---\n{material(method, g["page"])}\n'
    # an answer that is not valid JSON is asked again once, unchanged (out/retry)
    for attempt_dir in (out, out / 'retry'):
        try:
            return parse_json(call_model(prompt, [], config, attempt_dir))
        except Exception as e:
            print('FAILED', method, g['name'], config, attempt_dir.name, e, flush=True)
    return {'rows': []}


def run(config, method, tid, gold, rep=1):
    g = gold[tid]
    out = RUNS / method / (f'{tid}_{config}' if rep == 1 else f'{tid}_{config}#r{rep}')
    grid = ask(g, method, config, out)
    # Reader-side fix, same for every method: the weak reader sometimes stops early and leaves whole rows out of its
    # JSON (e.g. 17 of T16's 24 rows). Rows it never answered are asked again, alone, with the same material.
    # Rows it did answer are never re-asked, so a wrong reading is not given a second chance.
    answered = {norm_key(r.get('item', '')) for r in grid.get('rows', [])}
    missing = [r for r in g['rows'] if norm_key(r) not in answered]
    if missing and len(missing) < len(g['rows']):
        extra = ask(dict(g, rows=missing), method, config, out / 'fill_missing_rows')
        grid = {'rows': grid.get('rows', []) + extra.get('rows', [])}
        write_json(out / 'fill_missing_rows' / 'rows.json', missing)
    write_json(out / 'final_grid.json', grid)
    s = score(g, grid)
    write_json(out / 'score.json', s)
    return method, tid, s


if __name__ == '__main__':
    args = sys.argv[1:]
    config = args.pop(0)
    tables, reps = None, 1
    if '--reps' in args:
        i = args.index('--reps')
        reps = int(args[i + 1])
        del args[i:i + 2]
    if '--tables' in args:
        i = args.index('--tables')
        args, tables = args[:i], args[i + 1:]
    gold = read_json(ROOT / 'gold.json')
    jobs = [(m, t, r) for r in range(1, reps + 1) for m in args for t in (tables or list(gold))]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for method, tid, s in pool.map(lambda j: run(config, j[0], j[1], gold, j[2]), jobs):
            print(config, method, tid, f'{sum(x["correct"] for x in s)}/{len(s)}', flush=True)
