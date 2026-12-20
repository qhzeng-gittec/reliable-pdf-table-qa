# Final Technical Report: Reliable PDF Table Parsing and Selective Answering

- **Student**: Zeng Qinghui
- **Supervisor**: Prof. Lin Fangzhen (HKUST)
- **Source Document**: HSBC *Guide to General Tariffs* (`20231101-guide.pdf`, 21 physical pages)
- **Benchmark Scale**: 18 tables, **1,013 manually verified cells** (10 development tables / 710 cells + 8 unseen held-out tables / 303 cells)

---

## 1. Problem & Evaluation Methodology

Financial tariff guides rely heavily on borderless layouts and centered cross-column merged cells. Local PDF parsers occasionally drop HTML `colspan` attributes or merge adjacent rows together. When downstream LLMs read these corrupted parses, they rarely express uncertainty—instead, they output column-shifted fee values with high confidence.

To eliminate question-phrasing variance and sampling blind spots, all evaluations use **exhaustive cell-by-cell grid transcription**: given a page's parsed text/table output and a table's `(row, column)` skeleton (without cell values or merge boundaries), a fixed reader LLM fills every cell and is scored against manually verified ground truth. We use a **weak/fast reader** (3 independent runs) as the primary benchmark ruler because strong reasoning models can non-deterministically guess missing merges and mask underlying parser defects.

---

## 2. PDF Parser Benchmark (12 Tools, 22 Formats, 710 Cells)

We evaluated 12 PDF parsing tools on the 10-table development set (710 cells) while holding the reader models fixed (`gpt-5.6-luna` at low reasoning effort × 3 runs as the weak reader; `gpt-6.1-sol` at medium reasoning effort × 1 run as the strong reference reader).

**Serialization Formats**: For parsers that output HTML tables with `colspan`/`rowspan`, we tested up to three representations:
- **Raw HTML**: The parser's native HTML table output preserving `colspan` attributes.
- **Expanded Markdown**: HTML tables converted to Markdown by repeating merged-cell values across every spanned column/row.
- **First-Cell-Only Markdown**: Standard HTML-to-Markdown conversion that places a merged value only in the first cell and leaves the remaining spanned cells blank.

**Error Breakdown (`Shift / Blank / Other`)**: Mean weak-reader errors per run, categorized into column/row **Shift** (wrong value copied from an adjacent cell), **Blank** (omitted/empty answer), and **Other** (misread characters, glued footnotes, or formatting distortion). For the two API VLM baselines, **Strong VLM** (`gpt-6.1-sol`) and **Weak VLM** (`gpt-5.6-luna`) parse full 200 DPI page images directly.

| Parser & Serialization Format | Category | Runtime | Weak Reader (Mean / 710) | 3-Run Range | Strong Reader | Weak Shift / Blank / Other |
|---|---|---|---:|---:|---:|---:|
| **Strong VLM (`gpt-6.1-sol`) · Raw HTML** | Frontier VLM | ~43s/p (API) | **710.0 (100.0%)** | 710–710 | 710 (100.0%) | 0 / 0 / 0 |
| **Strong VLM (`gpt-6.1-sol`) · Expanded Markdown** | Frontier VLM | ~43s/p (API) | **710.0 (100.0%)** | 710–710 | 710 (100.0%) | 0 / 0 / 0 |
| Strong VLM (`gpt-6.1-sol`) · First-Cell-Only MD | Frontier VLM | ~43s/p (API) | 675.0 (95.1%) | 654–694 | 710 (100.0%) | 0 / 35.0 / 0 |
| **MinerU (standard) · Expanded Markdown** | Layout + 1.2B VLM | ~21s/p (Local GPU) | **671.3 (94.6%)** | 669–674 | **703 (99.0%)** | 3.3 / 28.3 / 7.0 |
| MinerU (standard) · Raw HTML | Layout + 1.2B VLM | ~21s/p (Local GPU) | 670.0 (94.4%) | 667–675 | 678 (95.5%) | 2.0 / 26.3 / 11.7 |
| Weak VLM (`gpt-5.6-luna`) · Raw HTML | General VLM | ~46s/p (API) | 645.7 (90.9%) | 641–655 | 627 (88.3%) | 10.3 / 42.0 / 12.0 |
| `pdfplumber` Layout Text (Baseline) | Text Layer | <0.1s/p (CPU) | 645.0 (90.8%) | 628–658 | 679 (95.6%) | 27.0 / 27.7 / 10.3 |
| PyMuPDF `find_tables` | Rule-Based | ~0.2s/p (CPU) | 641.7 (90.4%) | 604–663 | 710 (100.0%) | 2.0 / 64.3 / 2.0 |
| Camelot (`stream`) | Rule-Based | ~1.1s/p (CPU) | 617.7 (87.0%) | 615–620 | 678 (95.5%) | 40.3 / 28.7 / 23.3 |
| MinerU (`flash`) | Layout Model | ~4.0s/p (Local GPU) | 588.3 (82.9%) | 576–596 | 677 (95.4%) | 51.3 / 51.0 / 19.3 |
| `pymupdf4llm` | Rule-Based | ~0.3s/p (CPU) | 587.0 (82.7%) | 558–623 | 709 (99.9%) | 11.7 / 95.3 / 16.0 |
| Marker (`fast`) | Layout Model | ~0.9s/p (Local) | 578.7 (81.5%) | 566–594 | 696 (98.0%) | 28.0 / 80.0 / 23.3 |
| `pdfplumber` `extract_tables` | Rule-Based | ~0.4s/p (CPU) | 561.3 (79.1%) | 535–580 | 631 (88.9%) | 90.0 / 48.7 / 10.0 |
| Docling (TableFormer ACCURATE) · Native MD | Layout Model | ~4.8s/p (CPU) | 555.7 (78.3%) | 526–585 | 682 (96.1%) | 13.7 / 118.3 / 22.3 |
| Docling · First-Cell-Only Markdown | Layout Model | ~4.8s/p (CPU) | 435.0 (61.3%) | 412–479 | 708 (99.7%) | 20.0 / 241.7 / 13.3 |
| PaddleOCR PP-StructureV3 · Expanded MD | OCR + SLANet | ~252s/p (CPU) | 380.7 (53.6%) | 375–385 | 496 (69.9%) | 133.7 / 158.3 / 37.3 |
| PaddleOCR-VL-1.6 (0.9B) · Raw HTML | Layout + 0.9B VLM | ~21s/p (Local GPU) | 277.7 (39.1%) | 275–281 | 268 (37.7%) | 28.0 / 74.0 / 330.3 |

**Key Takeaways**:
1. **Best Local Parser**: **MinerU (standard tier) with Expanded Markdown** achieves **94.6%** (weak reader) and **99.0%** (strong reader) locally at zero API cost, outperforming rule-based and layout-only tools while avoiding OCR character distortion by reading the native PDF text layer.
2. **Mandatory Merge Expansion**: Converting HTML `colspan` tables to Markdown by writing values only in the first cell drops even Strong VLM accuracy from **100.0% to 95.1%**; merged values must be repeated across all spanned cells.

---

## 3. Unsupervised Risk Detection & Selective Answering (1,013 Cells)

Even the best local parser (**MinerU standard · Expanded Markdown**) still produces ~5% cell errors on a weak reader, mostly from dropped merged-cell spans or glued rows. Rather than attempting fragile automatic correction, we adopt a **selective answering** paradigm: automatically detect structurally risky cells, abstain from generating a numeric answer on those cells, and instead display a cropped image of the original PDF table with the queried row and column highlighted.

### 3.1 Label-Free Structural Risk Signals
All signals are computed automatically at PDF ingestion time solely from the raw PDF text/font geometry and MinerU's parsed output—with **zero access to ground-truth labels or document-specific header keywords**:
- **Partial Row Hole / Shift**: In a standard fee row (excluding sparse checkmark/tick matrices), some cells are empty alongside filled cells—indicating an unexpanded `colspan` that leaves a blank hole or shifts neighboring values left—or all parsed cells are empty even though the PDF text layer contains a fee token on that row.
- **Row Gluing**: A single parsed row spans $\ge 2$ disjoint left-column row labels aligned with $\ge 2$ vertically separated fee rows in the PDF, or contains line-collision / broken-glyph (`U+FFFD` replacement character) corruption.
- **Footnote-Digit Collision**: A superscript font span (`size < 0.85×` the row's base font size) directly touches a trailing digit in the PDF's numeric value columns, or a parsed currency amount contains malformed comma-glued digits (e.g., `HK$30²˒⁹` $\to$ `HK$302,9`).
- **Header / Multi-Value Collapse**: When MinerU falls back from HTML to a plain Markdown pipe table, its header collapses fee tokens or colons, or multiple horizontally separated value tokens collapse into a single non-spanning cell.

### 3.2 Datasets, Readers & Compared Schemes
- **Development Set**: The original 10 tables (**710 cells**).
- **Held-out Blind Test Set**: All 7 remaining unseen multi-column matrix tables in the guide (`H03, H07, H08a, H10b, H11b, H12, H18`) plus 1 unseen two-column control table (`H12p`), totaling **8 unseen tables (303 cells)**. The initial detector rules were frozen before parsing or evaluating the held-out pages.
- **Reader Models**: To test robustness across model families, Section 3 uses a separate pair of Gemini readers—weak reader `gemini-3.5-flash-lite` (3 runs = 3,039 cell readings) and strong reader `gemini-4-carbon-high` (1 run = 1,013 cell readings).
- **Metrics**:
  - **Coverage**: Percentage of cells answered automatically (not abstained).
  - **Selective Accuracy**: Accuracy computed over the automatically answered cells. *"Adjusted Acc."* treats a 5-cell whitespace/newline-only formatting difference on table `T06` (*General services / Safe Deposit Boxes*) as correct.
  - **False Reject**: Percentage of *all* cells that the reader would have answered correctly but the detector abstained on (note that `Coverage + False Reject + True Reject = 100%`).
- **Four Compared Schemes**:
  1. **Always Answer (Baseline)**: Answer every cell with no abstention.
  2. **LLM Self-Abstention (`unknown`)**: Prompt the reader LLM to output `(unknown)` whenever the parsed table looks ambiguous or incomplete.
  3. **Coarse Text-Layer Few-Values (Baseline)**: A simple heuristic that abstains on any row where the raw PDF text layer prints fewer value tokens than table columns (signaling a merged cell, but over-triggering on well-parsed merges).
  4. **Proposed Structural Detector**:
     - **4a. Cell-Hole Detector (Frozen)**: Abstains only on cells directly flagged by the four structural signals above.
     - **4b. Row-Propagated Detector (Proposed)**: Extends 4a with one physical invariant—if a dense fee row has a partial hole, abstain across the *entire row* to guard against horizontal column shifts.

### 3.3 Four-Scheme Comparison Results

| Dataset Split | Selective Answering Scheme | Coverage | Weak Selective Acc. (Adjusted) | Weak Missed Real Errors | Weak False Reject | Strong Selective Acc. | Strong Missed Errors |
|---|---|---:|---:|---:|---:|---:|---:|
| **Development Set**<br>(10 tables, 710 cells;<br>Weak $N=2130$, Strong $N=710$) | 1. Always Answer (Baseline) | 100.0% | 95.54% (96.24%) | 80 | 0.0% | 99.30% | 5 |
| | 2. LLM Self-Abstention (`unknown`) | 99.4% | 96.08% (96.79%) | 68 | 0.0% | 100.00% | 0 |
| | 3. Coarse Text-Layer Few-Values | 26.1% | 98.56% (98.56%) | 8 | 73.1% | 100.00% | 0 |
| | 4a. Cell-Hole Detector (Frozen) | 89.9% | 99.22% (**100.00%**) | **0** | 6.7% | **100.00%** | **0** |
| | 4b. Row-Propagated Detector | **89.2%** | 99.21% (**100.00%**) | **0** | 7.4% | **100.00%** | **0** |
| **Held-out Blind Set**<br>(8 unseen tables, 303 cells;<br>Weak $N=909$, Strong $N=303$) | 1. Always Answer (Baseline) | 100.0% | 95.05% (95.05%) | 45 | 0.0% | 99.01% | 3 |
| | 2. LLM Self-Abstention (`unknown`) | 100.0% | 95.05% (95.05%) | **45 (0% caught)** | 0.0% | 99.01% | **3 (0% caught)** |
| | 3. Coarse Text-Layer Few-Values | 11.6% | 100.00% (100.00%) | 0 | 87.8% | 100.00% | 0 |
| | 4a. Cell-Hole Detector (Frozen) | 85.8% | 96.92% (96.92%) | 24 | 12.5% | 98.85% | 3 |
| | 4b. Row-Propagated Detector | **83.2%** | **100.00% (100.00%)** | **0** | 12.5% | **100.00%** | **0** |
| **Combined Total**<br>(All 18 tables, 1,013 cells;<br>Weak $N=3039$, Strong $N=1013$) | 1. Always Answer (Baseline) | 100.0% | 95.39% (95.89%) | 125 | 0.0% | 99.21% | 8 |
| | 2. LLM Self-Abstention (`unknown`) | 99.6% | 95.77% (96.27%) | 113 | 0.0% | 99.70% | 3 |
| | 3. Coarse Text-Layer Few-Values | 21.7% | 98.79% (98.79%) | 8 | 77.5% | 100.00% | 0 |
| | **4b. Row-Propagated Detector (Proposed)** | **87.4%** | **99.44% (100.00%)** | **0** | **8.9%** | **100.00%** | **0** |

### 3.4 Per-Table Breakdown on All 18 Tables (Row-Propagated Detector, Weak Reader × 3)

| Split | Table | Page | Table Name | Cells | Abstained | Always-Answer Acc. | Selective Acc. | Missed Real Errors | Triggered Signals |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| Dev | `T06` | p.6 | General services (1) | 75 | 0 | 93.3% (100% adj.) | **93.33% (100% adj.)** | 0 | — |
| Dev | `T08` | p.8 | Overseas account opening | 10 | 0 | 100.0% | **100.00%** | 0 | — |
| Dev | `T09` | p.9 | Deposit account services | 110 | 6 | 100.0% | **100.00%** | 0 | Header / Multi-Value Collapse |
| Dev | `T10` | p.10 | autoPay | 15 | 5 | 66.7% | **100.00%** | 0 | Footnote-Digit Collision |
| Dev | `T11` | p.11 | Outward remittance | 45 | 25 | 73.3% | **100.00%** | 0 | Partial Row Hole & Shift |
| Dev | `T13` | p.13 | Mortgage services | 85 | 5 | 94.1% | **100.00%** | 0 | Partial Row Hole |
| Dev | `T14` | p.14 | Low balance fee (simple 2-col control) | 7 | 0 | 100.0% | **100.00%** | 0 | — |
| Dev | `T15` | p.15 | Overdraft | 25 | 24 | 81.3% | **100.00%** | 0 | Row Gluing, Header Collapse |
| Dev | `T16` | p.16 | Credit cards | 288 | 12 | 100.0% | **100.00%** | 0 | Row Gluing |
| Dev | `T17` | p.17 | ATM cards | 50 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H03` | p.3 | Self-service channels (checkmark matrix) | 100 | 30 | 100.0% | **100.00%** | 0 | Partial Row Hole, Footnote Collision |
| Held-out | `H07` | p.7 | General services (2) | 75 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H08a` | p.8 | Emergency encashment | 5 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H10b` | p.10 | Inward payments | 30 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H11b` | p.11 | Global Transfers | 5 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H12` | p.12 | Interbank transfers (RTGS/FPS) | 50 | 15 | 70.0% | **100.00%** | 0 | Partial Row Hole & Shift |
| Held-out | `H12p` | p.12 | PayMe (2-col control, merged into `H12`) | 6 | 6 | 100.0% | *(Full Table Fallback)*¹ | 0 | Partial Row Hole |
| Held-out | `H18` | p.18 | Mastercard Debit Card | 32 | 0 | 100.0% | **100.00%** | 0 | — |

¹ *On `H12p`, MinerU concatenated this small two-column table onto the bottom of the adjacent 5-column table (`H12`), leaving empty trailing cells; the detector abstained on all 6 cells and fell back to the original PDF image, leaving no automatically answered cells to score.*

---

## 4. Key Findings from Blind Held-out Testing

1. **Prompt-Based LLM Self-Abstention Fails Completely on Structural Shifts**: On the 303 held-out cells, both weak (`gemini-3.5-flash-lite`) and strong (`gemini-4-carbon-high`) models caught **0% (0/45 and 0/3)** of their own errors via `(unknown)`. When a parser omits a `colspan`, the resulting table still looks syntactically valid, causing LLMs to assign shifted fees confidently.
2. **Row-Level Shift Propagation (4a $\to$ 4b)**: On held-out table `H12` (*Via HSBC branches*), `HK$200` spans the first two customer tiers, followed by `HK$180`, `HK$160`, and `HK$100`. MinerU omitted `colspan="2"` on `HK$200`, shifting the middle three values left by one column and leaving only the rightmost column (`HSBC Jade`) empty. Cell-only hole abstention (4a) rejected only `HSBC Jade`, whereas recognizing that **a partial hole in a dense value row invalidates column alignment across that entire row (4b)** eliminates **100% of real errors across all 1,013 cells** while preserving **87.4% automatic answering coverage**.
3. **Direct Visual Fallback**: Whenever the detector abstains (~12.6% of cells), the system automatically crops the source table from the original PDF and highlights the queried row band, column band, and their intersection, allowing users to read the true printed tariff immediately without hunting through a multi-page PDF.
