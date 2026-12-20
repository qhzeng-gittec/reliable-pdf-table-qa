"""Experiment 5 Step 2–3: Parse unseen pages with MinerU and run Gemini readers on Dev (710) + Held-out (303) = 1,013 cells.

Uses the local CLIProxyAPI endpoint (http://127.0.0.1:8317/v1/chat/completions):
  weak   -> gemini-3.5-flash-lite  (3 repetitions per table)
  strong -> gemini-4-carbon-high   (1 repetition per table)

Input material is fixed to `mineru_standard__md_expanded` (MinerU standard tier, merged HTML cells expanded to Markdown).
"""
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from common import PDF, ROOT, TASK, norm_key, parse_json, page_text, read_json, score, skeleton, write_json
from exp4_read import material

PROXY_URL = os.environ.get('GEMINI_PROXY_URL', 'http://127.0.0.1:8317/v1/chat/completions')
PROXY_KEY = os.environ.get('GEMINI_PROXY_KEY', 'codex-local-test')
GEMINI_MODELS = {
    'weak': 'gemini-3.5-flash-lite',
    'strong': 'gemini-4-carbon-high',
}
RUNS_OUT = ROOT / 'exp5_gemini_runs'
MINERU_EXE = ROOT.parent / '.venv_mineru/Scripts/mineru-kit.exe'
MINERU_OUT = ROOT / 'exp4_parse_out/mineru_standard'
PLUMBER_OUT = ROOT / 'exp4_parse_out/plumber_text'


def ensure_parsed_pages(pages):
    """Parse any missing pages with MinerU standard tier (local GPU) and plumber_text."""
    MINERU_OUT.mkdir(parents=True, exist_ok=True)
    PLUMBER_OUT.mkdir(parents=True, exist_ok=True)
    for p in pages:
        pfile = PLUMBER_OUT / f'p{p:03}.md'
        if not pfile.exists():
            pfile.write_text(page_text(p), encoding='utf-8')

    missing = [p for p in pages if not (MINERU_OUT / f'p{p:03}.md').exists()]
    if not missing:
        return
    if not MINERU_EXE.exists():
        raise FileNotFoundError(f'MinerU executable not found: {MINERU_EXE}')

    work = Path(tempfile.mkdtemp(prefix='mineru_exp5_'))
    pdf_copy = work / 'guide.pdf'
    shutil.copy(PDF, pdf_copy)
    mineru_env = dict(
        os.environ,
        PYTHONIOENCODING='utf-8',
        MINERU_HOME='D:/tmp/mineru_home',
        HF_HOME='D:/tmp/hf_cache',
        MODELSCOPE_CACHE='D:/tmp/modelscope_cache',
    )
    for p in missing:
        out_dir = work / f'p{p:03}'
        t0 = time.time()
        cmd = [str(MINERU_EXE), 'parse', str(pdf_copy), '-o', str(out_dir), '--tier', 'standard', '--pages', str(p)]
        res = subprocess.run(
            cmd,
            env=mineru_env,
            capture_output=True,
            text=True,
            encoding='utf-8',
        )
        mds = list(out_dir.rglob('*.md'))
        if res.returncode != 0 or not mds:
            raise RuntimeError(f'MinerU failed on page {p}: {(res.stderr or res.stdout)[-1000:]}')
        md = mds[0].read_text(encoding='utf-8')
        md = re.sub(r'data:image/[a-z]+;base64,[A-Za-z0-9+/=]+', 'image', md)
        (MINERU_OUT / f'p{p:03}.md').write_text(md, encoding='utf-8')
        print(f'[MinerU standard] page {p:03d} parsed in {time.time() - t0:.1f}s', flush=True)


def call_gemini(prompt: str, config: str, out_dir: Path, timeout: int = 180) -> str:
    """Call Gemini through the local OpenAI-compatible proxy; resumable if answer.txt exists."""
    answer_file = out_dir / 'answer.txt'
    if answer_file.exists() and answer_file.read_text(encoding='utf-8').strip():
        return answer_file.read_text(encoding='utf-8')
    out_dir.mkdir(parents=True, exist_ok=True)
    model = GEMINI_MODELS[config]
    (out_dir / 'prompt.txt').write_text(prompt, encoding='utf-8')
    payload = json.dumps({
        'model': model,
        'messages': [{'role': 'user', 'content': prompt}],
        'temperature': 0.2 if config == 'weak' else 0.0,
    }).encode('utf-8')

    last_err = None
    start = time.monotonic()
    for attempt in range(1, 4):
        req = urllib.request.Request(
            PROXY_URL,
            data=payload,
            headers={'Authorization': f'Bearer {PROXY_KEY}', 'Content-Type': 'application/json'},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            text = (data['choices'][0]['message'].get('content') or '').strip()
            if not text:
                raise RuntimeError('Empty content returned from Gemini proxy')
            answer_file.write_text(text, encoding='utf-8')
            write_json(out_dir / 'metadata.json', {
                'config': config,
                'model': model,
                'attempt': attempt,
                'duration_seconds': round(time.monotonic() - start, 2),
                'prompt_sha256': hashlib.sha256(prompt.encode('utf-8')).hexdigest(),
                'usage': data.get('usage', {}),
            })
            return text
        except Exception as err:
            last_err = err
            time.sleep(3 * attempt)
    raise RuntimeError(f'Gemini call failed for {out_dir}: {last_err}')


def _ask_grid(g: dict, config: str, out_dir: Path) -> dict:
    prompt = TASK.format(name=g['name'], page=g['page'], sk=json.dumps(skeleton(g), ensure_ascii=False, indent=1))
    prompt += f'\n--- PDF PAGE {g["page"]}, PARSED CONTENT ---\n{material("mineru_standard__md_expanded", g["page"])}\n'
    for attempt_dir in (out_dir, out_dir / 'retry'):
        raw = call_gemini(prompt, config, attempt_dir)
        try:
            return parse_json(raw)
        except json.JSONDecodeError:
            continue
    raise ValueError(f'Model returned invalid JSON twice for {out_dir}')


def run_one(split_name: str, tid: str, g: dict, config: str, rep: int):
    suffix = f'{tid}_{config}' if rep == 1 else f'{tid}_{config}#r{rep}'
    out_dir = RUNS_OUT / split_name / suffix
    grid = _ask_grid(g, config, out_dir)
    answered = {norm_key(r.get('item', '')) for r in grid.get('rows', [])}
    missing = [r for r in g['rows'] if norm_key(r) not in answered]
    if missing and len(missing) < len(g['rows']):
        extra = _ask_grid(dict(g, rows=missing), config, out_dir / 'fill_missing_rows')
        grid = {'rows': grid.get('rows', []) + extra.get('rows', [])}
        write_json(out_dir / 'fill_missing_rows/rows.json', missing)
    write_json(out_dir / 'final_grid.json', grid)
    scored = score(g, grid)
    write_json(out_dir / 'score.json', scored)
    ok = sum(x['correct'] for x in scored)
    print(f'[{split_name}] {suffix:18s} -> {ok}/{len(scored)}', flush=True)
    return split_name, tid, config, rep, ok, len(scored)


def main():
    dev = read_json(ROOT / 'gold.json')
    heldout = read_json(ROOT / 'gold_heldout.json')
    all_pages = sorted({g['page'] for g in list(dev.values()) + list(heldout.values())})
    ensure_parsed_pages(all_pages)

    jobs = []
    for split_name, dataset in (('dev', dev), ('heldout', heldout)):
        for tid, g in dataset.items():
            for rep in (1, 2, 3):
                jobs.append((split_name, tid, g, 'weak', rep))
            jobs.append((split_name, tid, g, 'strong', 1))

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(run_one, *job) for job in jobs]
        for fut in concurrent.futures.as_completed(futures):
            fut.result()


if __name__ == '__main__':
    main()
