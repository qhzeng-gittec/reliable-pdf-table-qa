
### combined (weak = main reader, strong = reference)

| 解析方法 | 类别 | 弱模型读（3 次平均） | 3 次范围 | 强模型读（1 次） | 差距 | 弱：列错位 | 弱：留空 | 弱：其他错 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 强模型 VLM · 原始输出（HTML） (`vlm_strong_html`) | 大 VLM | 710 (100.0%) | 710–710 | 710 (100.0%) | +0.0 | 0 | 0 | 0 |
| 强模型 VLM · 展开式 Markdown (`vlm_strong_html__md_expanded`) | 大 VLM | 710 (100.0%) | 710–710 | 710 (100.0%) | +0.0 | 0 | 0 | 0 |
| 强模型 VLM · 只写第一格的 Markdown (`vlm_strong_html__md_first`) | 大 VLM | 675 (95.1%) | 654–694 | 710 (100.0%) | +4.9 | 0 | 35 | 0 |
| MinerU（standard 档）· 展开式 Markdown (`mineru_standard__md_expanded`) | 版面模型+小 VLM | 671.3 (94.6%) | 669–674 | 703 (99.0%) | +4.5 | 3.3 | 28.3 | 7 |
| MinerU（standard 档）· 原始输出（HTML） (`mineru_standard`) | 版面模型+小 VLM | 670 (94.4%) | 667–675 | 678 (95.5%) | +1.1 | 2 | 26.3 | 11.7 |
| 弱模型 VLM · 原始输出（HTML） (`vlm_weak_html`) | 大 VLM | 645.7 (90.9%) | 641–655 | 627 (88.3%) | -2.6 | 10.3 | 42 | 12 |
| pdfplumber 纯文字（基线） (`plumber_text`) | 纯文字 | 645 (90.8%) | 628–658 | 679 (95.6%) | +4.8 | 27 | 27.7 | 10.3 |
| 弱模型 VLM · 展开式 Markdown (`vlm_weak_html__md_expanded`) | 大 VLM | 642.7 (90.5%) | 640–645 | 684 (96.3%) | +5.8 | 10.7 | 44.7 | 12 |
| PyMuPDF find_tables (`pymupdf_tables`) | 规则抽表 | 641.7 (90.4%) | 604–663 | 710 (100.0%) | +9.6 | 2 | 64.3 | 2 |
| Camelot stream (`camelot_stream`) | 规则抽表 | 617.7 (87.0%) | 615–620 | 678 (95.5%) | +8.5 | 40.3 | 28.7 | 23.3 |
| MinerU（flash 档） (`mineru_flash`) | 版面模型 | 588.3 (82.9%) | 576–596 | 677 (95.4%) | +12.5 | 51.3 | 51 | 19.3 |
| pymupdf4llm (`pymupdf4llm`) | 规则抽表 | 587 (82.7%) | 558–623 | 709 (99.9%) | +17.2 | 11.7 | 95.3 | 16 |
| Marker（fast 档） (`marker_md`) | 版面模型 | 578.7 (81.5%) | 566–594 | 696 (98.0%) | +16.5 | 28 | 80 | 23.3 |
| pdfplumber extract_tables (`plumber_tables`) | 规则抽表 | 561.3 (79.1%) | 535–580 | 631 (88.9%) | +9.8 | 90 | 48.7 | 10 |
| Docling · 自带 Markdown (`docling_md`) | 版面模型 | 555.7 (78.3%) | 526–585 | 682 (96.1%) | +17.8 | 13.7 | 118.3 | 22.3 |
| Docling · 展开式 Markdown (`docling_html__md_expanded`) | 版面模型 | 532.7 (75.0%) | 515–564 | 657 (92.5%) | +17.5 | 13.3 | 139.3 | 24.7 |
| Docling · 原始输出（HTML） (`docling_html`) | 版面模型 | 515.7 (72.6%) | 514–518 | 660 (93.0%) | +20.3 | 9.7 | 159.7 | 25 |
| Docling · 只写第一格的 Markdown (`docling_html__md_first`) | 版面模型 | 435 (61.3%) | 412–479 | 708 (99.7%) | +38.5 | 20 | 241.7 | 13.3 |
| PP-StructureV3 · 展开式 Markdown (`paddle_html__md_expanded`) | OCR 表格识别 | 380.7 (53.6%) | 375–385 | 496 (69.9%) | +16.2 | 133.7 | 158.3 | 37.3 |
| PP-StructureV3 · 原始输出（HTML） (`paddle_html`) | OCR 表格识别 | 351 (49.4%) | 326–383 | 428 (60.3%) | +10.8 | 90.3 | 232 | 36.7 |
| PaddleOCR-VL · 原始输出（HTML） (`paddlevl_html`) | 版面模型+小 VLM | 277.7 (39.1%) | 275–281 | 268 (37.7%) | -1.4 | 28 | 74 | 330.3 |
| PaddleOCR-VL · 展开式 Markdown (`paddlevl_html__md_expanded`) | 版面模型+小 VLM | 276 (38.9%) | 268–281 | 277 (39.0%) | +0.1 | 29.7 | 64.7 | 339.7 |
