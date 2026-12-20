# 操作与验证手册 (Operations Manual)

本文档提供解析实验、选择性拒答信号分析、交互 Demo 构建及会议纪要生成的标准执行命令、验证步骤与回滚方法。

## 一、运行环境映射

各 PDF 解析器因底层深度学习框架冲突，分别安装在项目根目录的独立虚拟环境中；读表评测、汇总与 Demo 构建使用系统主 Python（需安装 `pymupdf`、`pdfplumber`、`beautifulsoup4`、`pillow`）：

| 环境路径 | 对应工具与脚本 |
|---|---|
| 系统主 `python` | `exp4_parse_simple.py`、`exp4_parse_vlm.py`、`exp4_read.py`、`exp4_summarize.py`、`exp5_signals.py`、`demo/build_data.py` |
| `.venv_mineru\Scripts\python.exe` | `exp4_parse_mineru.py`（MinerU 4.2 flash / standard，本地 GPU） |
| `.venv_docling\Scripts\python.exe` | `exp4_parse_docling.py`（Docling 2 TableFormer ACCURATE） |
| `.venv_marker\Scripts\python.exe` | `exp4_parse_marker.py`（Marker 2.2 fast 模式） |
| `.venv_paddle\Scripts\python.exe` | `exp4_parse_paddle.py`（PaddleOCR PP-StructureV3） |
| `.venv_paddlevl\Scripts\python.exe` | `exp4_parse_paddlevl.py`（PaddleOCR-VL-1.6 0.9B，本地 GPU） |

---

## 二、标准执行流程

以下命令均在 `benchmark_tables/` 目录下执行（`cd d:\projects\港科课程\IP-Lin\benchmark_tables`）：

### 1. 运行 PDF 解析器（生成 `exp4_parse_out/<method>/pXXX.md`）
```powershell
# 规则类基线解析器（pdfplumber / PyMuPDF / pymupdf4llm / Camelot）
python exp4_parse_simple.py

# MinerU 本地 GPU 解析（推荐选定基座：standard）
..\.venv_mineru\Scripts\python.exe exp4_parse_mineru.py standard

# 其他对比解析器（按需执行）
..\.venv_docling\Scripts\python.exe exp4_parse_docling.py
..\.venv_marker\Scripts\python.exe exp4_parse_marker.py
..\.venv_paddle\Scripts\python.exe exp4_parse_paddle.py
..\.venv_paddlevl\Scripts\python.exe exp4_parse_paddlevl.py
python exp4_parse_vlm.py strong
```

### 2. 运行固定读表模型逐格评测（生成 `exp4_runs/`）
`exp4_read.py` 具有幂等断点续跑特性：已存在非空 `answer.txt` 的目录会自动复用，不会重复消耗模型调用。
```powershell
# 弱模型读 3 次（含展开式 Markdown 变体）
python exp4_read.py weak mineru_standard mineru_standard__md_expanded --reps 3

# 强模型读 1 次作参照
python exp4_read.py strong mineru_standard mineru_standard__md_expanded --reps 1
```

### 3. 生成解析方法对比汇总
```powershell
# 汇总 22 种输入的 710 格得分，更新 exp4_results.json
python exp4_summarize.py --combined
```

### 4. 运行选择性回答风险检测与 Gemini 留出盲测（生成 `exp5_out/`）
```powershell
# 构建留出盲测集金标准（8 张未测表，303 格）及局部原表图
python build_heldout_gold.py

# 解析未测页（自动绑定 D:/tmp/mineru_home 缓存）并用本地反代 Gemini（127.0.0.1:8317）跑全部 18 张表（幂等断点续跑）
python -u exp5_run_gemini.py

# 计算四方案对照指标并渲染拒答十字高亮截图（exp5_out/fallbacks/）
python exp5_evaluate.py

# （可选）复现早期基于实验 4 历史记录的第 1 步离线信号分析
python exp5_signals.py
```

### 5. 重新生成正式会议纪要与结题报告 PDF（按需）
```powershell
python ..\minutes\make_minutes_all.py
python ..\minutes\make_final_report.py
```

---

## 三、验证步骤 (Verification)

每次修改汇总、信号检测或环境结构后，依次执行以下无模型调用检查：
1. **解析汇总完整性验证**：运行 `python exp4_summarize.py --combined`，确认输出包含全部 22 种输入方法，且 `mineru_standard__md_expanded` 弱模型均值为 `671.3 (94.6%)`、强模型为 `703 (99.0%)`。
2. **风险信号与留出盲测回归验证**：运行 `python exp5_evaluate.py`，确认 `exp5_out/gemini_report.md` 生成成功且全集 `R1_auto_row` 有效回答漏检真错数为 `0`。

---

## 四、回滚与恢复规程 (Rollback)

- **派生统计文件回滚**：`exp4_results.json`、`exp5_out/*`、`submission/*` 均为纯确定性派生文件；若实验性改动导致统计异常，还原对应 `.py` 脚本后重新执行上述第 3–5 步即可 100% 复原。
- **读表重跑隔离**：`exp4_runs/<method>/` 下保存了历史模型原始输出（`answer.txt`、`metadata.json`）。测试新解析配置或新方法时，务必使用新的 `<method>` 目录名，切勿直接覆盖已有运行目录；若某次新增运行损坏，仅删除该新增 `<method>` 子目录即可回滚。
