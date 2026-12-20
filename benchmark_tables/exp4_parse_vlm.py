"""Experiment 4: a vision-language model used as the parser. Page image (200 DPI) -> Markdown with HTML tables.
  vlm_strong_html   gpt-6.1-sol (medium) parses the full page image
  vlm_weak_html     gpt-5.6-luna (low) parses the full page image
The model sees only the page image; no PDF text layer. Same isolated Codex CLI call as every other experiment.
Run: python exp4_parse_vlm.py <strong|weak>
"""
import concurrent.futures, sys, time
from common import *

PROMPT = ('Convert the attached PDF page into Markdown so that a reader who never sees the image can recover every '
          'table cell exactly. Rules:\n'
          '- Keep headings, notes and footnotes as plain Markdown text, in reading order.\n'
          '- Write every table as an HTML <table>. Use rowspan/colspan wherever one printed value or header covers '
          'several rows or columns, so every value sits under exactly the columns it applies to.\n'
          '- Keep multi-level headers as separate header rows.\n'
          '- Copy text and amounts exactly as printed, including footnote markers (write them as plain digits after '
          'the word, e.g. "HK$50 3"). Do not summarise, translate or correct anything.\n'
          'Output only the Markdown.')
PAGES_USED = sorted({v['page'] for v in TABLES.values()})


def parse(config, page):
    out = ROOT / 'exp4_vlm_runs' / f'{config}_p{page:03}'
    text = call_model(PROMPT, [page_png(page)], config, out)
    text = re.sub(r'^```(?:markdown|md|html)?\s*|```\s*$', '', text.strip())
    return page, text


if __name__ == '__main__':
    config = sys.argv[1]
    dest = ROOT / 'exp4_parse_out' / f'vlm_{config}_html'
    dest.mkdir(parents=True, exist_ok=True)
    start = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for page, text in pool.map(lambda p: parse(config, p), PAGES_USED):
            (dest / f'p{page:03}.md').write_text(text, encoding='utf-8')
            print(config, page, len(text), flush=True)
    write_json(dest / 'timing.json', {'seconds_wall': round(time.time() - start, 1), 'parallel': 3})
