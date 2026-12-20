"""Shared helpers for the systematic table experiments (benchmark_tables).

Model calls go through Codex CLI in an empty temp directory with tools disabled,
so the model sees only the prompt text and the attached images.
"""
import hashlib
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
PDF = PROJECT / '20231101-guide.pdf'
PAGES = ROOT / 'pages'                              # original pdfplumber layout text + 200 DPI page PNGs
# The desktop app moves its bundled CLI to a new hashed folder on every update (was bin/2e5e00daee91c61d/ until
# 2026-11): use the most recently updated one.
CLI = max(Path('C:/Users/Administrator/AppData/Local/OpenAI/Codex/bin').glob('*/codex.exe'), key=lambda p: p.stat().st_mtime)
DISABLED = ['shell_tool', 'unified_exec', 'view_image', 'apps', 'plugins', 'multi_agent', 'browser_use',
            'browser_use_external', 'computer_use', 'image_generation', 'memories', 'hooks',
            'skill_search', 'tool_suggest', 'in_app_browser']

# The two model configurations compared throughout.
CONFIGS = {
    'weak': ('gpt-5.6-luna', 'low'),
    'strong': ('gpt-6.1-sol', 'medium'),   # gpt-6-astra hit 429 rate limits on 2026-11-05
    'gold': ('gpt-6-astra', 'high'),      # only for drafting the gold, then human-reviewed
    'gold2': ('gpt-6.1-sol', 'high'),     # independent second draft for disagreement review
}

# Ten tables chosen to cover the structure types found by structure_audit.
TABLES = {
    'T06': dict(page=6, name='General services (1)', kind='merged cells across customer columns'),
    'T08': dict(page=8, name='Overseas account opening', kind='merged cells, small table'),
    'T09': dict(page=9, name='Deposit account services', kind='two-level header, many N/A'),
    'T10': dict(page=10, name='autoPay', kind='merged cells + footnotes'),
    'T11': dict(page=11, name='Outward remittance', kind='long table, merged cells'),
    'T13': dict(page=13, name='Mortgage services', kind='internal merged column (PIA+One)'),
    'T14': dict(page=14, name='Integrated account low balance fee', kind='simple two-column (control)'),
    'T15': dict(page=15, name='Overdraft', kind='parent/child header'),
    'T16': dict(page=16, name='Credit cards', kind='rotated/garbled header text'),
    'T17': dict(page=17, name='ATM cards', kind='merged cells'),
}


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def page_text(page):
    return (PAGES / f'p{page:03}.txt').read_text(encoding='utf-8')


def page_png(page):
    return PAGES / f'p{page:03}.png'


def call_model(prompt, images, config, out_dir, timeout=900):
    """Run one isolated Codex CLI call. Saves prompt, answer, events and metadata in out_dir.
    Returns the answer text. Skips the call if an answer already exists (resumable)."""
    out_dir = Path(out_dir)
    answer_file = out_dir / 'answer.txt'
    if answer_file.exists() and answer_file.read_text(encoding='utf-8').strip():
        return answer_file.read_text(encoding='utf-8')
    out_dir.mkdir(parents=True, exist_ok=True)
    model, effort = CONFIGS[config]
    work = Path(tempfile.mkdtemp(prefix='hsbc_tab_'))
    cmd = [str(CLI), 'exec', '--ignore-user-config', '--ephemeral', '--skip-git-repo-check', '-C', str(work),
           '-s', 'read-only', '--json', '--color', 'never', '-m', model,
           '-c', f'model_reasoning_effort="{effort}"', '-c', 'project_doc_max_bytes=0',
           '-c', 'web_search="disabled"', '-c', 'approval_policy="never"', '-o', str(answer_file)]
    for feature in DISABLED:
        cmd += ['--disable', feature]
    for image in images:
        cmd += ['-i', str(image)]
    cmd += ['-']
    (out_dir / 'prompt.txt').write_text(prompt, encoding='utf-8')
    meta = {'config': config, 'model': model, 'effort': effort, 'images': [str(i) for i in images],
            'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
            'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    start = time.monotonic()
    for attempt in range(3):
        with (out_dir / 'events.jsonl').open('w', encoding='utf-8') as out, \
             (out_dir / 'stderr.txt').open('w', encoding='utf-8') as err:
            result = subprocess.run(cmd, input=prompt, text=True, encoding='utf-8', stdout=out, stderr=err,
                                    timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode == 0 and answer_file.exists() and answer_file.read_text(encoding='utf-8').strip():
            break
        time.sleep(5)
    events = [json.loads(l) for l in (out_dir / 'events.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    meta.update(exit_code=result.returncode, attempts=attempt + 1, duration_seconds=round(time.monotonic() - start, 1),
                usage=[e.get('usage') for e in events if e.get('type') == 'turn.completed'])
    write_json(out_dir / 'metadata.json', meta)
    if result.returncode:
        raise RuntimeError(f'CLI failed: {out_dir}')
    return answer_file.read_text(encoding='utf-8')


def parse_json(text):
    """Extract the first JSON object/array from a model answer."""
    text = text.strip()
    m = re.search(r'```(?:json)?\s*(.*?)```', text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find('{'), text.find('[')) if i >= 0], default=0)
    return json.loads(text[start:])


def norm_value(v):
    """Normalise a fee value for comparison: case, spaces, punctuation variants."""
    s = str(v).strip().lower()
    s = re.sub(r'\$?\s*\\checkmark(?:\s*\^\s*\{?[\d,]+\}?)?\s*\$?', '✓', s)
    s = re.sub(r'\$\s*\^\s*\{?[\d,*§±~@#†]+\}?\s*\$', '', s)
    s = s.replace('✔', '✓').replace('√', '✓').replace('®', '')
    s = re.sub('[¹²³⁰-⁹^*§±~@#†]', '', s)     # superscript footnote marks & symbols
    s = re.sub(r'(?<=✓)\s*\d{1,2}(?:,\d{1,2})*$', '', s)            # footnote digit after checkmark: "✓2"
    s = re.sub(r'(?<=[a-z]{4})\d{1,2}(?=$|[\s,.;)])', '', s)       # footnote digit glued to a word: "cheque2"
    s = s.replace('\u2019', "'").replace('\u2013', '-').replace('\u2014', '-')
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'\s*([,/()%+-])\s*', r'\1', s)
    s = s.replace('hkd', 'hk$').replace('usd', 'us$')
    s = s.rstrip('.')
    s = re.sub(r'(?<=[\d%a-z)])\s+\d{1,2}(,\d{1,2})*$', '', s)   # trailing footnote markers, e.g. "hk$30 2,9"
    if s in ('n/a', 'na', 'not applicable', '-', '--'):
        s = 'n/a'
    if s in ('waived', 'waive', 'free', 'free of charge'):
        s = 'waived'
    return s


def norm_key(s):
    return re.sub(r'[^a-z0-9$%]+', ' ', str(s).lower()).strip()


def amounts(v):
    # thousands separators only in valid positions, so a trailing footnote comma ("hk$30,") is not part of the amount
    num = r'\d+(?:,\d{3})*(?:\.\d+)?'
    return re.findall(rf'(?:hk|us)\${num}|rmb ?{num}|\d+(?:\.\d+)?%', norm_value(v or ''))


def same_value(pred, gold):
    """Cell match: exact after normalisation; for long text cells (>40 chars) the amounts must match in order."""
    a, b = norm_value(pred), norm_value(gold)
    if a == b:
        return True
    if len(b) > 40 and amounts(b):
        return amounts(a) == amounts(b)
    return False


TASK = (
    'Fill in every cell of the table "{name}" on PDF page {page} of a historical HSBC tariff guide, using only the supplied material. '
    'Rows and columns are given below. A value printed once across several columns applies to every column it spans. '
    'Copy values exactly as printed (e.g. "HK$1,000 per request", "Waived", "N/A"); write "(blank)" for an empty cell and '
    '"(unknown)" if you cannot determine the value reliably. Output JSON only: '
    '{{"rows": [{{"item": "<row exactly as given>", "values": {{"<column exactly as given>": "<value>"}}}}]}}\n\nSKELETON:\n{sk}\n'
)


def skeleton(g):
    return {'columns': g['columns'], 'rows': g['rows']}


def score(g, grid):
    got = {norm_key(r.get('item', '')): r.get('values', {}) for r in grid.get('rows', [])}
    rows = []
    for c in g['cells']:
        vals = got.get(norm_key(c['row']), {})
        v = vals.get(c['column'], '(missing)')
        rows.append({
            'row': c['row'],
            'column': c['column'],
            'gold': c['value'],
            'pred': v,
            'correct': same_value(v, c['value']),
            'unknown': norm_value(v) in ('(unknown)', '(missing)'),
        })
    return rows
