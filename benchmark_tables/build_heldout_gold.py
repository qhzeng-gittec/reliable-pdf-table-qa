"""Build the held-out gold dataset (gold_heldout.json, 8 unseen tables, 303 cells) and table crops.

Covers 100% of the remaining multi-column matrix tables in 20231101-guide.pdf that were NOT included
in the 10-table development set (gold.json), plus an unseen two-column control table (H12p):
  H03   page 3   Self-service channels (20x5 = 100 cells; checkmark matrix with font ToUnicode corruption)
  H07   page 7   General services (2)  (15x5 = 75 cells; multi-tier cross-column merges)
  H08a  page 8   Emergency encashment  (1x5  = 5 cells; cross-column merge)
  H10b  page 10  Inward payments       (6x5  = 30 cells; cross-column merges + footnotes)
  H11b  page 11  Global Transfers      (1x5  = 5 cells; N/A + Waived cross-column merges)
  H12   page 12  Interbank transfers   (10x5 = 50 cells; symbol footnotes + unlined multi-entry row)
  H12p  page 12  PayMe from HSBC       (6x1  = 6 cells; two-column control table)
  H18   page 18  Mastercard Debit Card (8x4  = 32 cells; 4-tier columns + long conditional merges)
Total: 8 tables, 303 manually verified cells.
"""
import fitz
from common import PDF, ROOT, read_json, write_json

CUST5 = [
    'Charge / Personal Customer',
    'Charge / Personal Integrated Account',
    'Charge / HSBC One',
    'Charge / HSBC Premier',
    'Charge / HSBC Jade',
]
CUST4 = [
    'Charge / Personal Integrated Account',
    'Charge / HSBC One',
    'Charge / HSBC Premier',
    'Charge / HSBC Jade',
]
CHAN5 = [
    'HSBC Internet Banking',
    'HSBC Mobile Banking',
    'Phonebanking / Automated',
    'Phonebanking / Personal',
    'Self-service banking',
]


def _make_table(page, name, kind, columns, row_specs):
    rows = [r for r, _ in row_specs]
    cells = []
    for r, vals in row_specs:
        assert len(vals) == len(columns), (name, r, len(vals), len(columns))
        for col, val in zip(columns, vals):
            cells.append({'row': r, 'column': col, 'value': val, 'reviewed': True})
    return {'page': page, 'name': name, 'kind': kind, 'columns': columns, 'rows': rows, 'cells': cells}


def _t(flags):
    return ['✓' if f else '(blank)' for f in flags]


def build_heldout():
    out = {}

    out['H03'] = _make_table(
        3, 'Self-service channels', 'checkmark matrix, symbol font corruption in PDF text layer', CHAN5,
        [
            ('Check balance', _t([1, 1, 1, 1, 1])),
            ('Deposit', _t([0, 0, 0, 0, 1])),
            ('Withdrawal', _t([0, 0, 0, 0, 1])),
            ('Transfer', _t([1, 1, 1, 1, 1])),
            ('Pay bills', _t([1, 1, 1, 0, 1])),
            ('Trade securities', _t([1, 1, 1, 1, 0])),
            ('Trade unit trusts', _t([1, 0, 1, 1, 0])),
            ('Place Time Deposits', _t([1, 1, 0, 1, 0])),
            ('Place Deposit Plus', _t([1, 1, 0, 1, 0])),
            ('Buy insurance', _t([1, 1, 0, 1, 1])),
            ('Outward telegraphic transfer', _t([1, 1, 1, 1, 0])),
            ('Global Transfers', _t([1, 1, 0, 0, 0])),
            ('Other global payments', _t([0, 1, 0, 0, 0])),
            ('Hong Kong dollar interbank transfer', _t([1, 1, 0, 0, 0])),
            ('Foreign Currency Exchange Services', _t([1, 1, 0, 0, 1])),
            ('Passbook update', _t([0, 0, 0, 0, 1])),
            ('Personal information update', _t([1, 0, 0, 1, 0])),
            ('Cheque-book request', _t([0, 0, 1, 1, 1])),
            ('Check credit card transactions', _t([1, 1, 0, 1, 0])),
            ('Set up Standing Instructions', _t([1, 1, 0, 0, 0])),
        ],
    )

    g_guar = '2% p.a. (minimum HK$1,000)'
    g_pda = 'Circumstantial (HK$500 per request)'
    out['H07'] = _make_table(
        7, 'General services (2)', 'merged cells across customer columns', CUST5,
        [
            ('Special clearing arrangement (mark good) > To issue a special clearing memo to general customers for delivery to the cheque’s/draft’s issuing bank',
             ['HK$60 plus other bank charges'] * 5),
            ('Special clearing arrangement (mark good) > Direct delivery of a cheque, draft, etc to the drawee bank for clearing',
             ['Minimum HK$200 plus other bank charges'] * 5),
            ('Request for Banker’s report > Account address confirmation', ['Waived'] * 5),
            ('Request for Banker’s report > Bank reference letter', ['Waived'] * 5),
            ('Banker’s guarantee > To issue a standard utility guarantee on behalf of a customer',
             [g_guar, g_guar, g_guar, g_guar, 'Waived']),
            ('Certificate of balance > To certify the balance of each account', ['Waived'] * 5),
            ('Certificate of balance > To certify the deposit interest earned on each account', ['Waived'] * 5),
            ("Personal data access request (including application for copy of voice call record and 'Chat with us' / 'HSBC HK RM CHAT' Transcript)",
             [g_pda, g_pda, g_pda, g_pda, 'Waived']),
            ('Request for document copies > Account history report (for Passbook Savings and Time Deposit only up to seven calendar years)',
             ['Waived'] * 5),
            ('Request for document copies > Copies of statement/interim statement/historical consolidated statement/voucher/paid cheque/duplicate advice slip/transaction summary > Each copy (not page)',
             ['Waived'] * 5),
            ('Other services > Local and overseas courier service', ['HK$100'] * 5),
            ('Standing instructions > To set up, amend or suppress payment(s) upon each instruction > Via HSBC Internet Banking /HSBC Mobile Banking',
             ['Waived'] * 5),
            ('Standing instructions > To set up, amend or suppress payment(s) upon each instruction > Via HSBC Branches',
             ['HK$70', 'HK$70', 'HK$70', 'Waived', 'Waived']),
            ('Special payment requests > To any account with HSBC not using Bank’s standard form (where accepted by the Bank)',
             ['HK$150 per transaction'] * 5),
            ('Special payment requests > To a third party account with HSBC using Bank’s standard form not submitted at branch',
             ['HK$150 per transaction'] * 5),
        ],
    )

    out['H08a'] = _make_table(
        8, 'Emergency encashment services', 'merged cells, small table', CUST5,
        [
            ('Emergency encashment services > Each request', ['US$20', 'US$20', 'Waived', 'Waived', 'Waived']),
        ],
    )

    out['H10b'] = _make_table(
        10, 'Inward payments', 'merged cells + footnotes', CUST5,
        [
            ('Telegraphic transfer > Proceeds credited to an account with HSBC', ['Waived'] * 5),
            ('Payment of demand draft drawn on HSBC in Hong Kong > Proceeds credited to an account with HSBC', ['Waived'] * 5),
            ('Payment of demand draft drawn on other local banks > Proceeds credited to an account with HSBC of the same currency or with exchange rate quoted from the local drawee bank over the telephone',
             ['Waived'] * 5),
            ('Purchase of clean bills (demand draft/ clean cheque) drawn on overseas banks credit to an HSBC account > Each demand draft issued by HSBC Group member/ by non-HSBC bank or each cheque issued by companies/ personal entities',
             ['Waived'] * 5),
            ('Payment of clean bills (demand draft/ clean cheque) drawn on overseas banks sent for collection > Each demand draft/cheque',
             ['Waived'] * 5),
            ('Each clean bill (demand draft/ clean cheque) returned unpaid for any reason', ['HK$150'] * 5),
        ],
    )

    out['H11b'] = _make_table(
        11, 'Global Transfers', 'merged cells, small table', CUST5,
        [
            ('Global Transfers > Each Transfer', ['N/A', 'N/A', 'Waived', 'Waived', 'Waived']),
        ],
    )

    rtgs_amd = 'HK$250 plus any additional charges levied by the beneficiary bank'
    fps_can = 'Our handling charge will be waived plus any additional charges levied by other Participants'
    out['H12'] = _make_table(
        12, 'Interbank fund transfers (RTGS / FPS)', 'merged cells + symbol footnotes + unlined multi-entry', CUST5,
        [
            ('Payment through Real Time Gross Settlement (RTGS) > Each real time outward RTGS payment to the credit of an account held with other local banks > Via HSBC Internet Banking',
             ['Waived'] * 5),
            ('Payment through Real Time Gross Settlement (RTGS) > Each real time outward RTGS payment to the credit of an account held with other local banks > Via HSBC Mobile Banking',
             ['Waived'] * 5),
            ('Payment through Real Time Gross Settlement (RTGS) > Each real time outward RTGS payment to the credit of an account held with other local banks > Via HSBC branches',
             ['HK$200', 'HK$200', 'HK$180', 'HK$160', 'HK$100']),
            ('Payment through Real Time Gross Settlement (RTGS) > Additional fee for handling instructions not using Bank’s standard form or instructions submitted by facsimile (where accepted by the Bank)',
             ['HK$150'] * 5),
            ('Payment through Real Time Gross Settlement (RTGS) > Each real time outward RTGS payment amendment/enquiry/cancellation/returned',
             [rtgs_amd] * 5),
            ('Payment through Real Time Gross Settlement (RTGS) > Each inward payment credited to an account with HSBC',
             ['Waived'] * 5),
            ('Payment through Faster Payment System (FPS) > Each Hong Kong dollar/Renminbi outward payment to the credit of an account held with other Participants > Via HSBC Internet Banking',
             ['Waived'] * 5),
            ('Payment through Faster Payment System (FPS) > Each Hong Kong dollar/Renminbi outward payment to the credit of an account held with other Participants > Via HSBC Mobile Banking',
             ['Waived'] * 5),
            ('Payment through Faster Payment System (FPS) > Each outward FPS payment cancellation request to other Participants',
             [fps_can] * 5),
            ('Payment through Faster Payment System (FPS) > Each inward payment from other Participants and credited to an account with HSBC',
             ['Waived'] * 5),
        ],
    )

    out['H12p'] = _make_table(
        12, 'PayMe from HSBC', 'simple two-column (control)', ['Charge'],
        [
            ('Credit Card/ Bank Account Top-Up > HSBC Credit Card/ Bank Account', ['Free']),
            ('Credit Card/ Bank Account Top-Up > Non-HSBC Credit Card/ Bank Account', ['Free']),
            ('P2P Payment', ['Free']),
            ('Bank Account Fund out > HSBC bank account', ['Free']),
            ('Bank Account Fund out > Non-HSBC bank account', ['Free']),
            ('Payments to Businesses using PayMe for Business > PayMe Account', ['Free']),
        ],
    )

    repl_fee = 'HK$50 (for replacement of a lost or damaged card that has been held by the customer for more than three months but less than two years)'
    out['H18'] = _make_table(
        18, 'Mastercard Debit Card', '4-tier columns, merged cells + multi-line conditions', CUST4,
        [
            ('Annual fee', ['Waived'] * 4),
            ('Overseas ATM cash withdrawal > From the HSBC Group’s ATM network outside of HK', ['Waived'] * 4),
            ('Overseas ATM cash withdrawal > From non-HSBC Group’s ATM network outside of HK (Mastercard/ Cirrus network)',
             ['HK$40 per transaction', 'HK$40 per transaction', 'Waived', 'Waived']),
            ('Local ATM cash withdrawal > From the HSBC Group’s ATM network in HK', ['No charge'] * 4),
            ('Local ATM cash withdrawal > From non-HSBC Group’s ATM network in HK (Mastercard/ Cirrus network)',
             ['HK$25 per transaction', 'HK$25 per transaction', 'HK$25 per transaction', 'Waived']),
            ('Foreign currency transaction fee > For cash withdrawal transactions', ['Waived'] * 4),
            ('Foreign currency transaction fee > For purchase or online transactions', ['Waived'] * 4),
            ('Card replacement fee', [repl_fee, repl_fee, repl_fee, 'Waived']),
        ],
    )
    return out


CROP_SRC = {
    'H03': 'p003_matrix_1',
    'H07': 'p007_matrix_1',
    'H08a': 'p008_matrix_1',
    'H10b': 'p010_matrix_2',
    'H11b': 'p011_matrix_2',
    'H12': 'p012_matrix_1',
    'H12p': 'p012_simple_17',
    'H18': 'p018_matrix_1',
}


if __name__ == '__main__':
    heldout = build_heldout()
    write_json(ROOT / 'gold_heldout.json', heldout)
    bboxes = {t['id']: t['bbox'] for t in read_json(ROOT / 'geometry/tables.json')}
    doc = fitz.open(PDF)
    (ROOT / 'crops').mkdir(exist_ok=True)
    for tid, src in CROP_SRC.items():
        x0, y0, x1, y1 = bboxes[src]
        pg = doc[heldout[tid]['page'] - 1]
        clip = fitz.Rect(max(0, x0 - 8), max(0, y0 - 28), min(pg.rect.x1, x1 + 8), min(pg.rect.y1, y1 + 24))
        pg.get_pixmap(dpi=300, clip=clip).save(ROOT / 'crops' / f'{tid}.png')
    n_cells = sum(len(t['cells']) for t in heldout.values())
    print(f'Wrote gold_heldout.json: {len(heldout)} tables, {n_cells} cells, plus crops.')
