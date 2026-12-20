# 故障排查与常见陷阱手册 (Diagnosis & Pitfalls)

本文档集中记录 PDF 复杂表格解析、多工具环境运行及风险检测评测中的所有已知陷阱与解决方案。

## 1. 环境与运行故障

### 1.1 中文工作区路径导致原生解析库报错
- **现象**：工作区路径含中文字符（`港科课程`）时，Camelot / pdfminer、Marker、MinerU 或 PaddleOCR 底层的 C++ 库无法打开 PDF 或图片文件。
- **根因**：部分原生绑定在 Windows 下未按 UTF-8 处理文件路径。
- **解决**：所有调用外部原生解析器的脚本统一先将输入 PDF 或单页 PNG 复制到 `tempfile.gettempdir()` / `tempfile.mkdtemp()` 纯 ASCII 临时路径下执行解析，再将结果写回项目目录（参考 `exp4_parse_simple.py`、`exp4_parse_mineru.py`、`exp4_parse_paddle.py`）。

### 1.2 PaddleOCR 3.3.1 CPU 运行报 `ConvertPirAttribute2RuntimeAttribute`
- **现象**：在 `.venv_paddle` 中使用 `PPStructureV3(device='cpu')` 默认参数启动时报 oneDNN / PIR 属性转换异常。
- **解决**：初始化 `PPStructureV3` 时显式传入 `enable_mkldnn=False`。

### 1.3 Marker Windows 下无法启用 `balanced` 模式
- **现象**：Marker 2.2 默认 `balanced` 模式依赖 vLLM 服务加载 Surya VLM，而 vLLM 原生不支持 Windows。
- **解决**：显式指定 `'mode': 'fast'`（Marker 在无 vLLM 时的官方回退模式）。

### 1.4 浏览器直接打开 `demo/index.html` 空白（`file://` 跨域拦截）
- **现象**：若前端用 `fetch('data.json')` 加载数据，本地双击打开 `file://` URL 会被浏览器 CORS 策略拦截。
- **解决**：`demo/build_data.py` 同时生成 `window.DEMO_DATA = ...`（`data.js`）和 `window.DEMO_PARSED = ...`（`parsed.js`），由 `<script src="...">` 直接同步加载，无需本地 HTTP 服务即可直开。

### 1.5 MinerU 未指定本地模型缓存目录导致冷启动重复下载权重
- **现象**：直接裸跑 `mineru-kit.exe parse` 时长时间卡住无输出，尝试向 `~/.mineru` 重新从 HuggingFace 拉取数 GB 权重。
- **根因**：本机预下载的 MinerU2.5-Pro 与版面模型缓存统一存放在 `D:\tmp\mineru_home` 和 `D:\tmp\hf_cache`。
- **解决**：调用 `mineru-kit.exe` 时显式注入环境变量 `MINERU_HOME=D:/tmp/mineru_home`、`HF_HOME=D:/tmp/hf_cache`、`MODELSCOPE_CACHE=D:/tmp/modelscope_cache`，单页 GPU 解析即可稳定在 ~18–25 秒完成。

---

## 2. PDF 表格解析与评分陷阱

### 2.1 HTML 转 Markdown 只填首格导致合并格准确率暴跌
- **现象**：普通 HTML→Markdown 转换器处理 `<td colspan="k">` 时只在第一格填值、其余 $k-1$ 格留空（`__md_first`），导致弱模型在大量单元格上答 `(blank)`（例如强 VLM 解析结果从 100% 跌至 95.1%，Docling 从 72.6% 跌至 61.3%）。
- **解决**：转换管道表时必须采用展开模式（`__md_expanded`，见 `exp4_read.py:html_to_md`），将合并格文本复制到其跨越的每一个 `(row, col)`。

### 2.2 现成版面/小 VLM 工具把跨多列居中值只塞进中间一列
- **现象**：汇丰收费表内部竖线极细（0.25pt 浅灰底白线）甚至省略竖线，仅将 `Waived` 居中印在 5 列上方（如 T11 汇出汇款）。MinerU standard 与 Docling 会将其识别为仅中间 `HSBC One` 一列有值、两侧 4 列为空，此时连展开式转换也无法恢复两侧空列。
- **应对**：这类“非空行局部空洞”不可强行靠规则猜值填补，应由 `B_empty` 风险信号精准捕获并触发**拒答 + 展示原表**。

### 2.3 PaddleOCR-VL 系统性吞掉表格内的 `$` 符号
- **现象**：PaddleOCR-VL-1.6 在正文中保留 `HK$`，但在表格块中将 75 处以上 `HK$150` 输出为 `HK150`，导致严格评分仅 38.9%。
- **根因**：模型内部将表格中的两个 `$` 误判为 LaTeX 数学公式定界符并剥离；若同表存在 `HK$` 与 `US$` 混排，后处理无法安全补回币种。

### 2.4 PDF 文字层上标脚注粘连进金额（`HK$30²˒⁹` → `HK$302,9`）
- **现象**：T10 自动转账表中金额紧跟上标脚注 `2,9`，PDF 文字层抽取为连续字符串 `HK$302,9`。不仅纯文字读表模型会照抄错值，连基于文字层字符串匹配的核验器也会误判 `HK$302,9` 合法通过。
- **应对**：必须检查 PDF `get_text("dict")` 的 span 字号与坐标（数字右侧紧贴字号 `< 0.85×` 的小字符即触发 `H_foot` 高风险信号）。

### 2.5 换行符差异造成的“评分假错”（Grading Artefact）
- **现象**：T06 保险箱一行（5 格），MinerU 弱模型回答与 `gold.json` 内容完全一致，仅相差一个换行/空白符，在未剥离空白的严格比较下被计为每次 5 格错误（3 次共 15 格）。
- **应对**：分析风险检测器漏检率时需区分真实读表错误与空白符假错（`exp5_signals.py` 中已通过 `artefact` 字段单列统计）。

---

## 3. 风险检测实验设计陷阱

### 3.1 禁止在风险检测器中泄露金标准结构或硬编码文档表头
- **陷阱**：离线分析脚本 `exp5_signals.py` 初版在计算 `B_glued`（行粘连）时读取了 `gold.json` 的真实行名列表，且 `geometry/detected.json` 来自硬编码了 `'HSBC One'` 等汇丰表头词的旧脚本。若不解耦，遇到新上传的无标签 PDF 或外行文档时信号将失效。
- **规范**：生产级自动风险检测（`R1_auto`）只能消费 **原始 PDF 对象 + MinerU 解析结果**，并在同文档未见表与跨机构新 PDF 上固定规则做盲测。

### 3.2 警惕“大模型自报不确定”的虚假安全感
- **实测教训**：即使在 Prompt 中明确允许输出 `(unknown)`，当解析器丢列或粘行时，弱模型仅在 4.3% 的错格上自报 `(unknown)`，其余 95%+ 错格均自信输出错误结果或空值。可靠性门控必须建立在外部客观结构与几何信号之上，不能依赖 LLM 自我评估。
