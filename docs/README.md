# 项目地图与文档导航中心 (Project Map & Index)

本文档是人类开发者与 AI 协作的统一入口，涵盖清理后的工作区全景地图、核心资产索引与下一步研发路线。

## 一、核心文档导航

| 目录 / 文件 | 用途说明 |
|---|---|
| **[final_report.md](final_report.md)** | **项目简洁数字总结报告（实验 4 解析横评 + 实验 5 零先验选择性拒答 1,013 格完整数据表）** |
| [architecture/system-overview.md](architecture/system-overview.md) | 系统稳定架构与边界：解析选型、零先验风险检测、选择性拒答与原表回退机制 |
| [ops/benchmark-and-demo.md](ops/benchmark-and-demo.md) | 可执行操作手册：多虚拟环境映射、解析评测命令、验证步骤与回滚流程 |
| [adr/001-cell-grid-evaluation-and-mineru-expanded.md](adr/001-cell-grid-evaluation-and-mineru-expanded.md) | ADR-001：为何采用全单元格穷举评测（弃用人工设计问题）及选定 MinerU 展开式 Markdown |
| [adr/002-selective-answering-with-table-fallback.md](adr/002-selective-answering-with-table-fallback.md) | ADR-002：为何从“程序自动纠错”转向“自动风险检测 + 拒答展示原表”的选择性预测范式 |
| [diagnosis.md](diagnosis.md) | 故障排查与踩坑手册（中文路径兼容、合并格展开、LaTeX `$` 丢失、上标粘连、过拟合陷阱） |

---

## 二、工作区目录地图 (Workspace Map)

早期探索阶段的零散问答实验（`benchmark*`、`structure_audit` 及实验 1–3）已全部清理并完成底层依赖解耦，当前仓库仅保留核心解析基准与选择性拒答研究资产：

```text
IP-Lin/
├── README.md                              # 项目单段总览入口
├── 20231101-guide.pdf                     # 基准测试源文档：汇丰《银行服务收费简介》（21 个物理页）
├── docs/                                  # 项目规范化文档体系（架构、运维、ADR、排障）
├── minutes/                               # 导师（Prof. Lin Fangzhen）会议纪要与归档
│   ├── 会议记录汇总.md                     # 第 1–4 次会议脉络与任务演进总览
│   ├── make_minutes_all.py                # 正式会议纪要 PDF 批量生成脚本
│   ├── sample-minutes.pdf                 # 会议纪要标准 PDF 模板
│   └── pdf/                               # 生成的 4 次正式纪要 PDF/预览图及首次原件
├── .venv_mineru/                          # MinerU 4.2（含 MinerU2.5-Pro 1.2B VLM）独立环境
├── .venv_docling/                         # Docling 2（TableFormer ACCURATE）独立环境
├── .venv_marker/                          # Marker 2.2（fast 模式）独立环境
├── .venv_paddle/                          # PaddleOCR PP-StructureV3 独立环境
├── .venv_paddlevl/                        # PaddleOCR-VL-1.6（0.9B）独立环境
└── benchmark_tables/                      # 核心实验工作区：PDF 解析基准 + 选择性拒答
    ├── gold.json                          # 人工审核金标准：10 张代表性复杂表、共 710 个单元格
    ├── gold_draft.json                    # 双模型交叉起草原始记录（供审核溯源）
    ├── review_sheet.csv / review.py       # 逐格人工审核表与金标准构建脚本
    ├── 人工审核说明.md                     # 数据集人工复核流程说明
    ├── pages/                             # 21 页基础图文对（p001..p021.txt 排版文本 + 200 DPI .png）
    ├── geometry/                          # 页面几何元数据（tables.json 27 个表区域坐标、detected.json）
    ├── crops/ / crop.py                   # 10 张基准表的 300 DPI 高清局部裁切图与裁切脚本
    ├── common.py                          # 公共基础库：隔离式模型调用、数值归一化、710 格评分函数
    ├── pdf_verify.py                      # PDF 文字层与列几何对齐核验辅助模块
    ├── exp4_parse_*.py                    # 实验 4：12 种解析工具的独立解析脚本（7 个入口文件）
    ├── exp4_parse_out/                    # 实验 4：各解析器按页输出的原始 Markdown/HTML 及耗时记录
    ├── exp4_vlm_runs/                     # 实验 4：通用大模型看图解析原始调用日志
    ├── exp4_read.py                       # 实验 4：固定读表模型（尺子）逐格读取与格式展开转换
    ├── exp4_runs/                         # 实验 4：22 种输入 × 弱模型 3 次 / 强模型 1 次完整评分记录
    ├── exp4_summarize.py                  # 实验 4：结果汇总脚本（生成 exp4_results.json 及对比表）
    ├── 实验4_解析方法对比.md               # 实验 4 完整实验报告（含 `exp4_combined_table.md` 等）
    ├── gold_heldout.json / build_heldout_gold.py # 实验 5：第 2 层同文档留出盲测集（剩余 8 张表、303 格）
    ├── exp5_auto_risk.py                  # 实验 5：零先验全自动单元格结构风险检测器（R1_auto / R1_auto_row）
    ├── exp5_run_gemini.py                 # 实验 5：未测页 MinerU 解析 + 本地反代 Gemini 18 张表 1,013 格读表执行器
    ├── exp5_fallback_crop.py              # 实验 5：拒答时原表自动局部裁切与目标行列十字高亮渲染器
    ├── exp5_evaluate.py                   # 实验 5：四方案对照统计与高亮原表截图导出
    ├── exp5_gemini_runs/                  # 实验 5：Gemini 弱模型(×3)与强模型(×1)在 18 张表上的完整评分记录
    ├── exp5_signals.py                    # 实验 5（第 1 步）：18 项风险信号与帕累托前沿离线分析
    ├── exp5_out/                          # 实验 5：评测报告 `gemini_report.md`、JSON 统计与 `fallbacks/` 高亮图
    └── 实验5_选择性回答方案.md             # 实验 5 完整方案、离线分析与 Gemini 盲测实测报告
```

---

## 三、当前进展与核心结论

1. **已完成（实验 4 — 解析方法定型）**：
   - 在 10 张表（710 格）上固定读表模型，完成 12 种解析工具（共 22 种格式输入）对比（详见 [实验4_解析方法对比.md](../benchmark_tables/实验4_解析方法对比.md)）。
   - 确立本地最优基座：**MinerU（standard 档）+ 展开式 Markdown**。
2. **已完成（实验 5 — 零先验自动风险检测 + 留出集盲测 + 原表十字高亮回退）**：
   - 实现完全不读 `gold.json` 与汇丰专属表头词的 `exp5_auto_risk.py`，使用反代 Gemini（弱模型 `gemini-3.5-flash-lite` × 3 次、强模型 `gemini-4-carbon-high` × 1 次）在**开发集（10 张表 710 格）+ 留出盲测集（剩余全部 7 张多列表 + 1 张两列表，共 8 张表 303 格，合计 18 张表 1,013 格）**上完成四方案对照（详见 [gemini_report.md](../benchmark_tables/exp5_out/gemini_report.md)）：
     - **总是回答**：弱模型全集准确率 95.39%（125 处真错），强模型 99.21%（留出表 H12 因缺失 `colspan` 产生 3 处列左移真错）；
     - **LLM 自报拒答**：在留出集上对弱模型 45 处错误和强模型 3 处错误**拦截率均为 0%**（证实不能靠 Prompt 让模型自己拒答）；
     - **粗粒度少值行拒答**：全集覆盖率暴跌至 21.7%（留出集仅 11.6%）；
     - **零先验 `R1_auto_row` + 原表十字高亮回退**：全集覆盖率 **87.4%**，弱模型严格准确率 **99.44%**（剔除 T06 换行符假错后 **100.00%，0 漏检真错**），强模型在开发集与留出集上均达 **100.00%（0 漏检真错）**。
