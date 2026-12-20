"""Human review of the gold.
  python review.py sheet   -> review_sheet.csv: every cell; disagreements + a 10% random sample are marked for review
  python review.py build   -> gold.json from gold_draft.json + adjudications in review_sheet.csv (column final_value)
Review procedure: open crops/<table>.png, check each marked row, write the correct value in final_value
(leave empty to keep draft_value; __EXCLUDE__ removes a cell that is not really a table cell), put your initials in reviewer."""
import csv
import random
import sys
from common import *

SHEET = ROOT / 'review_sheet.csv'
FIELDS = ['table', 'page', 'row', 'column', 'draft_value', 'second_model', 'agree', 'needs_review', 'reason',
          'final_value', 'reviewer', 'note']

if sys.argv[1] == 'sheet':
    draft = read_json(ROOT / 'gold_draft.json')
    random.seed(3)
    old = {}
    if SHEET.exists():
        with SHEET.open(encoding='utf-8-sig') as f:
            old = {(r['table'], r['row'], r['column']): r for r in csv.DictReader(f)}
    rows = []
    for tid, t in draft.items():
        for c in t['cells']:
            sample = random.random() < 0.10
            need = (not c['agree']) or sample
            r = dict(table=tid, page=t['page'], row=c['row'], column=c['column'], draft_value=c['value'],
                     second_model=c['second_model'], agree=c['agree'], needs_review=need,
                     reason='models disagree' if not c['agree'] else ('10% spot check' if sample else ''),
                     final_value='', reviewer='', note='')
            prev = old.get((tid, c['row'], c['column']))
            if prev:
                r.update(final_value=prev['final_value'], reviewer=prev['reviewer'], note=prev['note'])
            rows.append(r)
    with SHEET.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(len(rows), 'cells,', sum(r['needs_review'] for r in rows), 'to review,',
          sum(not r['agree'] for r in rows), 'disagreements')

elif sys.argv[1] == 'build':
    draft = read_json(ROOT / 'gold_draft.json')
    with SHEET.open(encoding='utf-8-sig') as f:
        rev = {(r['table'], r['row'], r['column']): r for r in csv.DictReader(f)}
    gold, changed = {}, 0
    for tid, t in draft.items():
        cells = []
        for c in t['cells']:
            r = rev[(tid, c['row'], c['column'])]
            if r['final_value'].strip() == '__EXCLUDE__':
                changed += 1
                continue
            v = r['final_value'].strip() or c['value']
            changed += v != c['value']
            cells.append({'row': c['row'], 'column': c['column'], 'value': v,
                          'reviewed': r['needs_review'] == 'True' and bool(r['reviewer'].strip())})
        gold[tid] = {k: t[k] for k in ('page', 'name', 'kind', 'columns', 'rows')} | {'cells': cells}
    write_json(ROOT / 'gold.json', gold)
    print('gold.json written;', changed, 'cells changed by review')
