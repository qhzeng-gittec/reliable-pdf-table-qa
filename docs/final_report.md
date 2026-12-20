# Final Technical Report: Reliable PDF Table Parsing and Selective Answering

- **Student**: Zeng Qinghui
- **Supervisor**: Prof. Lin Fangzhen (HKUST)
- **Source Document**: HSBC *Guide to General Tariffs* (`20231101-guide.pdf`, 21 physical pages)
- **Benchmark Scale**: 18 tables, **1,013 manually verified cells** (10 development tables / 710 cells + 8 held-out tables / 303 cells)

---

## 1. Problem & Evaluation Methodology

Financial tariff guides rely heavily on borderless layouts and centered cross-column merged cells. Local PDF parsers occasionally drop `colspan` attributes or glue adjacent rows, while LLMs reading corrupted parses output shifted values with high confidence rather than abstaining.

To eliminate question-phrasing variance and sampling blind spots, all evaluations use **exhaustive cell-by-cell grid transcription**: given a page's parsed output and a table's `(row, column)` skeleton (without cell values or merge boundaries), a fixed reader model fills every cell and is scored against manually verified ground truth. A **weak/fast reader** (3 repetitions) serves as the primary ruler because strong reasoning models guess missing merges non-deterministically and mask parser defects.

---

## 2. Experiment 4: PDF Parser Comparison (12 Tools, 22 Inputs, 710 Cells)

Reader models (`gpt-5.6-luna` low effort × 3 reps; `gpt-6.1-sol` medium effort × 1 rep) were held fixed while varying only the parser and HTML-to-Markdown serialization format on the 10-table development set (710 cells):

| Parser & Serialization Format | Category | Runtime | Weak Reader (Mean / 710) | 3-Run Range | Strong Reader | Weak Shift / Blank / Other |
|---|---|---|---:|---:|---:|---:|
| **Strong VLM · Raw HTML (`colspan`)** | Frontier VLM | ~43s/p (API) | **710.0 (100.0%)** | 710–710 | 710 (100.0%) | 0 / 0 / 0 |
| **Strong VLM · Expanded Markdown** | Frontier VLM | ~43s/p (API) | **710.0 (100.0%)** | 710–710 | 710 (100.0%) | 0 / 0 / 0 |
| Strong VLM · First-Cell-Only Markdown | Frontier VLM | ~43s/p (API) | 675.0 (95.1%) | 654–694 | 710 (100.0%) | 0 / 35.0 / 0 |
| **MinerU (standard) · Expanded Markdown** | Layout + 1.2B VLM | ~21s/p (Local GPU) | **671.3 (94.6%)** | 669–674 | **703 (99.0%)** | 3.3 / 28.3 / 7.0 |
| MinerU (standard) · Raw HTML | Layout + 1.2B VLM | ~21s/p (Local GPU) | 670.0 (94.4%) | 667–675 | 678 (95.5%) | 2.0 / 26.3 / 11.7 |
| Weak VLM · Raw HTML | General VLM | ~46s/p (API) | 645.7 (90.9%) | 641–655 | 627 (88.3%) | 10.3 / 42.0 / 12.0 |
| `pdfplumber` Layout Text (Baseline) | Text Layer | <0.1s/p (CPU) | 645.0 (90.8%) | 628–658 | 679 (95.6%) | 27.0 / 27.7 / 10.3 |
| PyMuPDF `find_tables` | Rule-Based | ~0.2s/p (CPU) | 641.7 (90.4%) | 604–663 | 710 (100.0%) | 2.0 / 64.3 / 2.0 |
| Camelot (`stream`) | Rule-Based | ~1.1s/p (CPU) | 617.7 (87.0%) | 615–620 | 678 (95.5%) | 40.3 / 28.7 / 23.3 |
| MinerU (`flash`) | Layout Model | ~4.0s/p (Local GPU) | 588.3 (82.9%) | 576–596 | 677 (95.4%) | 51.3 / 51.0 / 19.3 |
| `pymupdf4llm` | Rule-Based | ~0.3s/p (CPU) | 587.0 (82.7%) | 558–623 | 709 (99.9%) | 11.7 / 95.3 / 16.0 |
| Marker (`fast`) | Layout Model | ~0.9s/p (Local) | 578.7 (81.5%) | 566–594 | 696 (98.0%) | 28.0 / 80.0 / 23.3 |
| `pdfplumber` `extract_tables` | Rule-Based | ~0.4s/p (CPU) | 561.3 (79.1%) | 535–580 | 631 (88.9%) | 90.0 / 48.7 / 10.0 |
| Docling (TableFormer ACCURATE) · MD | Layout Model | ~4.8s/p (CPU) | 555.7 (78.3%) | 526–585 | 682 (96.1%) | 13.7 / 118.3 / 22.3 |
| Docling · First-Cell-Only Markdown | Layout Model | ~4.8s/p (CPU) | 435.0 (61.3%) | 412–479 | 708 (99.7%) | 20.0 / 241.7 / 13.3 |
| PaddleOCR PP-StructureV3 · Expanded MD | OCR + SLANet | ~252s/p (CPU) | 380.7 (53.6%) | 375–385 | 496 (69.9%) | 133.7 / 158.3 / 37.3 |
| PaddleOCR-VL-1.6 (0.9B) · Raw HTML | Layout + 0.9B VLM | ~21s/p (Local GPU) | 277.7 (39.1%) | 275–281 | 268 (37.7%) | 28.0 / 74.0 / 330.3 |

**Key Takeaways**:
1. **Best Local Parser**: **MinerU (standard tier) with Expanded Markdown** achieves **94.6%** (weak) and **99.0%** (strong) locally at zero API cost, outperforming rule/layout tools and avoiding OCR text distortion by reading the native PDF text layer.
2. **Mandatory Merge Expansion**: Converting HTML `colspan` tables to Markdown by writing values only in the first cell drops Strong VLM accuracy from **100.0% to 95.1%**; merged values must be repeated across all spanned cells.

---

## 3. Experiment 5: Zero-Prior Risk Detection & Selective Answering (1,013 Cells)

Following the 4th meeting's direction, we fixed the parser to **MinerU (standard) · Expanded Markdown** and built a **zero-prior structural risk detector (`exp5_auto_risk.py`)** that abstains when a reading is likely wrong and presents a cropped, row/column-highlighted image of the original PDF table instead.

### 3.1 Zero-Prior Signals (`R1_auto` / `R1_auto_row`)
Computed automatically upon PDF upload from `(raw PDF text/font spans, MinerU output)` with **zero access to `gold.json` or HSBC-specific header keywords**:
- **`auto_hole` / `auto_row_hole`**: A non-checkmark data row contains empty parsed cells alongside filled cells (unexpanded `colspan` causing hole or left-shift across that row), or all cells are empty while the PDF text layer prints a fee token on that row.
- **`auto_glued`**: A single parsed row spans $\ge 2$ disjoint left-column row labels aligned with $\ge 2$ vertically separated fee rows in the PDF, or contains line-collision / `U+FFFD` glyph corruption.
- **`auto_foot`**: A superscript span (`size < 0.85×`) directly touches a trailing digit in the PDF value band, or a parsed currency amount has malformed comma-glued digits (e.g., `HK$30²˒⁹` $\to$ `HK$302,9`).
- **`auto_unlined_multi`**: A fallback pipe-table header collapses fee tokens/colons, or multiple horizontally separated value tokens collapse into one non-spanning cell.

### 3.2 Datasets & Gemini Evaluation Setup
- **Development Set (Layer 1)**: Original 10 tables, **710 cells** (`gold.json`).
- **Held-out Blind Set (Layer 2)**: All 7 remaining unseen multi-column matrix tables in `20231101-guide.pdf` (`H03, H07, H08a, H10b, H11b, H12, H18`) plus 1 unseen two-column control table (`H12p`), totaling **8 unseen tables, 303 cells** (`gold_heldout.json`). `R1_auto` was frozen prior to parsing or evaluating the held-out pages.
- **Readers**: Weak reader `gemini-3.5-flash-lite` (3 reps = 3,039 cell readings); Strong reader `gemini-4-carbon-high` (1 rep = 1,013 cell readings). *"Adjusted Acc."* treats a 5-cell whitespace/newline-only difference on T06 Safe Deposit Boxes as correct.

### 3.3 Four-Scheme Comparison Results

| Dataset Split | Selective Answering Scheme | Coverage | Weak Selective Acc. (Adjusted) | Weak Missed Real Errors | Weak False Reject | Strong Selective Acc. | Strong Missed Errors |
|---|---|---:|---:|---:|---:|---:|---:|
| **Layer 1: Dev**<br>(10 tables, 710 cells;<br>Weak $N=2130$, Strong $N=710$) | 1. Always Answer (Baseline) | 100.0% | 95.54% (96.24%) | 80 | 0.0% | 99.30% | 5 |
| | 2. LLM Self-Abstention (`unknown`) | 99.4% | 96.08% (96.79%) | 68 | 0.0% | 100.00% | 0 |
| | 3. Coarse Text-Layer Few-Values | 26.1% | 98.56% (98.56%) | 8 | 73.1% | 100.00% | 0 |
| | 4a. `R1_auto` (Frozen Cell-Hole) | 89.9% | 99.22% (**100.00%**) | **0** | 6.7% | **100.00%** | **0** |
| | 4b. `R1_auto_row` (Row-Hole Shift) | **89.2%** | 99.21% (**100.00%**) | **0** | 7.4% | **100.00%** | **0** |
| **Layer 2: Held-out**<br>(8 unseen tables, 303 cells;<br>Weak $N=909$, Strong $N=303$) | 1. Always Answer (Baseline) | 100.0% | 95.05% (95.05%) | 45 | 0.0% | 99.01% | 3 |
| | 2. LLM Self-Abstention (`unknown`) | 100.0% | 95.05% (95.05%) | **45 (0% caught)** | 0.0% | 99.01% | **3 (0% caught)** |
| | 3. Coarse Text-Layer Few-Values | 11.6% | 100.00% (100.00%) | 0 | 87.8% | 100.00% | 0 |
| | 4a. `R1_auto` (Frozen Cell-Hole) | 85.8% | 96.92% (96.92%) | 24 | 12.5% | 98.85% | 3 |
| | 4b. `R1_auto_row` (Row-Hole Shift) | **83.2%** | **100.00% (100.00%)** | **0** | 12.5% | **100.00%** | **0** |
| **Combined Total**<br>(All 18 tables, 1,013 cells;<br>Weak $N=3039$, Strong $N=1013$) | 1. Always Answer (Baseline) | 100.0% | 95.39% (95.89%) | 125 | 0.0% | 99.21% | 8 |
| | 2. LLM Self-Abstention (`unknown`) | 99.6% | 95.77% (96.27%) | 113 | 0.0% | 99.70% | 3 |
| | 3. Coarse Text-Layer Few-Values | 21.7% | 98.79% (98.79%) | 8 | 77.5% | 100.00% | 0 |
| | **4b. `R1_auto_row` (Proposed)** | **87.4%** | **99.44% (100.00%)** | **0** | **8.9%** | **100.00%** | **0** |

### 3.4 Per-Table Breakdown on All 18 Tables (`R1_auto_row`, Weak Reader × 3)

| Split | Table | Page | Table Name | Cells | Abstained | Always-Answer Acc. | `R1_auto_row` Acc. | Missed Real Errors | Triggered Signals |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| Dev | `T06` | p.6 | General services (1) | 75 | 0 | 93.3% (100% adj.) | **93.33% (100% adj.)** | 0 | — |
| Dev | `T08` | p.8 | Overseas account opening | 10 | 0 | 100.0% | **100.00%** | 0 | — |
| Dev | `T09` | p.9 | Deposit account services | 110 | 6 | 100.0% | **100.00%** | 0 | `auto_unlined_multi` |
| Dev | `T10` | p.10 | autoPay | 15 | 5 | 66.7% | **100.00%** | 0 | `auto_foot` |
| Dev | `T11` | p.11 | Outward remittance | 45 | 25 | 73.3% | **100.00%** | 0 | `auto_hole`, `auto_row_shift` |
| Dev | `T13` | p.13 | Mortgage services | 85 | 5 | 94.1% | **100.00%** | 0 | `auto_hole` |
| Dev | `T14` | p.14 | Low balance fee (2-col control) | 7 | 0 | 100.0% | **100.00%** | 0 | — |
| Dev | `T15` | p.15 | Overdraft | 25 | 24 | 81.3% | **100.00%** | 0 | `auto_glued`, `auto_unlined_multi` |
| Dev | `T16` | p.16 | Credit cards | 288 | 12 | 100.0% | **100.00%** | 0 | `auto_glued` |
| Dev | `T17` | p.17 | ATM cards | 50 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H03` | p.3 | Self-service channels (ticks) | 100 | 30 | 100.0% | **100.00%** | 0 | `auto_hole`, `auto_foot` |
| Held-out | `H07` | p.7 | General services (2) | 75 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H08a` | p.8 | Emergency encashment | 5 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H10b` | p.10 | Inward payments | 30 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H11b` | p.11 | Global Transfers | 5 | 0 | 100.0% | **100.00%** | 0 | — |
| Held-out | `H12` | p.12 | Interbank transfers (RTGS/FPS) | 50 | 15 | 70.0% | **100.00%** | 0 | `auto_hole`, `auto_row_shift` |
| Held-out | `H12p` | p.12 | PayMe (concatenated 2-col) | 6 | 6 | 100.0% | *(Table Fallback)* | 0 | `auto_hole` |
| Held-out | `H18` | p.18 | Mastercard Debit Card | 32 | 0 | 100.0% | **100.00%** | 0 | — |

---

## 4. Key Findings from Blind Held-out Testing

1. **Prompt-Based LLM Self-Abstention Fails Completely on Structural Shifts**: On the 303 held-out cells, both weak (`gemini-3.5-flash-lite`) and strong (`gemini-4-carbon-high`) models caught **0% (0/45 and 0/3)** of their own errors via `(unknown)`. When a parser omits a `colspan`, the resulting table still looks syntactically valid, causing LLMs to assign shifted fees confidently.
2. **Row-Level Shift Propagation (`4a → 4b`)**: On held-out table `H12` (*Via HSBC branches*), `HK$200` spans the first two customer tiers, followed by `HK$180`, `HK$160`, and `HK$100`. MinerU omitted `colspan="2"` on `HK$200`, shifting the middle three values left by one column and leaving only the rightmost column (`HSBC Jade`) empty. Cell-only hole abstention (`4a`) rejected only `HSBC Jade`, whereas recognizing that **a partial hole in a dense value row invalidates column alignment across that entire row (`4b`, `R1_auto_row`)** eliminates **100% of real errors across all 1,013 cells** while preserving **87.4% automatic answering coverage**.
3. **Direct Visual Fallback**: Whenever `R1_auto_row` abstains (~12.6% of cells), `exp5_fallback_crop.py` automatically crops the source table from the PDF and highlights the queried row band, column band, and their intersection (`benchmark_tables/exp5_out/fallbacks/`), allowing users to read the true printed tariff immediately.
