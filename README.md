# pathway-mechanism-figure — 使用与方法说明

可被 Agent 调用的 Skill：依据固定科研材料（机制论文/文字、源数据、既有图
源文件）**生成或编辑生物机制图与通路图**，方法是"机制规格 → 确定性渲染 →
机器核对"三段分离：Agent 只负责把材料提炼成带逐字证据的
`mechanism_spec.json`；布局（区室约束 + 拓扑分层 + 交叉规避）、相互作用
语义箭头（激活/抑制/结合/修饰/转运五类可区分端点）、图例（由规格自动
生成，图例-图面-数据一致由构造保证）、分层可编辑 SVG 与 PNG/PDF 导出全部
由确定性脚本完成；独立核对脚本做硬性门禁（证据逐字命中、实体/边覆盖、
图例自洽、语义-样式一致、区室位置、数值溯源、可读可编辑）。

## 依赖

- Python 3.8+（全部脚本仅用标准库）。
- PDF 文本提取（三选一，按序自动探测，全缺时如实报错）：
  `pdftotext`（poppler，推荐）、PyMuPDF (`fitz`)、`pypdf`。
- SVG 导出（五选一，按序自动探测）：`cairosvg`、`rsvg-convert`、
  `inkscape`、chromium 系无头浏览器（含常见安装路径探测）、
  matplotlib 回退重绘（会在 export_report 中标注为 fallback）。
  全部缺失时交付 SVG 并在报告中如实记录导出失败。
- 中文字体：matplotlib 可用时自动构建 CJK 回退链（`scripts/fonts.py`），
  核对器逐字形检查标签覆盖，缺字按 error 处理。
- 评测平台约定：Skill 安装于 `/skills/weekly-skill/`，案例输入
  `/input/case.json` 与 `/input/task.md`，工作目录 `/app/work`，
  交付 `/app/output/result.json` 及引用产物。

## 调用步骤

```bash
SK=/skills/weekly-skill          # 本地使用时指向本目录

# 1. 解析案例：清点材料、提取机制来源全文/源数据/既有图源；
#    --output 立即写诚实 stub result.json（最终由 build_result 覆盖）
#    --spec 预生成机制规格骨架
python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output \
    --answers /app/work/answers.json --spec /app/work/mechanism_spec.json

# 2. 由 Agent 按模板填写机制规格（绘制前必须完成；每条实体/边带逐字证据）
#    模板: $SK/templates/mechanism_spec.json  词表: $SK/docs/drawing_spec.md

# 3+4. 一键流水线（推荐）：渲染 → 导出(含像素检查) → 硬性门禁 → content_map
#      退出码即门禁结果；阶段留痕 check/pipeline_report.json
python $SK/scripts/run_pipeline.py --spec /app/work/mechanism_spec.json \
    --parsed /app/work/parsed --figure-dir /app/work/figure \
    --check-dir /app/work/check

# 3. 生成与导出（确定性，可重复；以下为分步命令）
python $SK/scripts/build_figure.py --spec /app/work/mechanism_spec.json \
    --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure.svg \
    --outdir /app/work/figure --formats png,pdf

# 3E. 编辑模式（材料含既有 SVG 或任务要求改图时）
#     子模式 A（优先）：在本 Skill 生成图上应用 edits，走完整门禁
#     子模式 B：直接编辑外部 SVG，核对时省略 --layout 并加 --svg-level basic
python $SK/scripts/edit_svg.py --source /input/<既有图>.svg \
    --edits /app/work/edits.json --outdir /app/work/figure

# 4. 机器核对（硬性门禁）：证据命中/覆盖/图例/语义/区室/数值/可读/导出
#    存在 error 时退出码为 1；未通过的图稿不得写入 result.json
python $SK/scripts/check_figure.py --spec /app/work/mechanism_spec.json \
    --svg /app/work/figure/figure.svg --layout /app/work/figure/layout.json \
    --parsed /app/work/parsed \
    --export-report /app/work/figure/export_report.json \
    --outdir /app/work/check
# 编辑模式加 --change-records /app/work/figure/change_records.json

# 4.5 自检（可选）：内置合成回归题集，正例通过 + 负例全部检出
python $SK/scripts/selfcheck.py

# 5a. 生成 content_map（图元→来源映射）与来源/修改记录
python $SK/scripts/build_content_map.py --spec /app/work/mechanism_spec.json \
    --figure-dir /app/work/figure --out /app/work/content_map.json \
    --export-report /app/work/figure/export_report.json \
    --check-report /app/work/check/check_report.json \
    --change-records-out /app/work/figure/change_records.json

# 5b. 组装最终交付（长文用 "@file:路径" 引用代替手工 JSON 转义；
#     契约字段同时写入 result.json 顶层与 result 对象）
python $SK/scripts/build_result.py --case /input/case.json \
    --answers /app/work/answers.json --outdir /app/output \
    --include /app/work/figure/figure.svg \
    --include /app/work/figure/figure.png \
    --include /app/work/figure/figure.pdf \
    --include /app/work/mechanism_spec.json \
    --include /app/work/content_map.json \
    --include /app/work/check/check_report.json \
    --include /app/work/figure/export_report.json \
    --include /app/work/figure/change_records.json
```

自查清单：`templates/checklist.md`。最小示例：`examples/minimal_example.md`
（示意输出，非正式案例结果）。

## 输入与输出

输入：`case.json`（含 `case_id`、`output_contract`）、`task.md`（图类型、
导出格式、图面约束）、材料文件（机制来源 PDF/文本、CSV/TSV/JSON 源数据、
既有 SVG/drawio 图源），自动清点于 `parsed/materials.json`。

输出（`/app/output/`）：

- `result.json`：`case_id`、诚实的 `status`（success/partial/failed）、
  契约字段（如 `editable_source`、`export_artifact`、`content_map`、
  `compliance_checks`、`exceptions`，同时位于顶层与 `result` 对象）、
  `evidence`、`sources`、`uncertainties`、`human_confirm`、`change_log`。
- `figure.svg`：分层可编辑源文件（layer-compartments/edges/nodes/labels/
  legend；`node:<id>` / `edge:<id>`；文本不转曲）。
- `figure.png` / `figure.pdf`：导出件，工具、DPI 与像素检查记录于
  `export_report.json`。
- `mechanism_spec.json`：全部实体/边/区室/编码及其逐字证据。
- `content_map.json`：图元 id → 来源文件/定位/引用的逐条映射。
- `check_report.json`：核对报告（errors/warnings/stats）。
- `change_records.json`：生成模式的来源记录或编辑模式的修改记录
  （改前/改后/命中/结构保持）。

## 适用范围与限制

- 通路类型：线性、分支、反馈环、多区室（膜/胞外/胞质/核等）均支持；
  实体 >40 时建议按主线/支线拆面板（多个规格文件分别渲染）。
- 数据编码：节点填色（发散色带）、边宽（证据强度）、虚线（转运/弱证据）；
  数值必须逐字见于源数据或全文。
- 编辑对象：SVG（drawio 可先导出 SVG 再编辑）；仅有位图时按可见内容重绘
  并在 uncertainties 说明。
- 限制：布局为确定性启发式（拓扑列 + 重心排序 + 交叉规避），个别复杂
  交叉会在 layout warnings 如实记录；不做统计计算（数值一律来自源数据）；
  图元语义判断（哪段文字算激活/抑制）由 Agent 在写规格时完成，核对脚本
  只验证规格-图面-材料三者一致。
- 失败处理：材料缺失、方向不明、命名歧义、数据与要求矛盾、导出失败分别
  写入 `uncertainties` / `human_confirm`；任何阶段失败都保留诚实的
  partial `result.json`。

## 创新点与边界（对照题目的五个突破方向）

1. **实体与命名规范**：八类实体分型词表 + 基因全大写斜体约定 + 重复标签
   强制消歧登记（核对 warning + human_confirm），同义名归一由 Agent 在
   规格层完成并留证据。
2. **相互作用语义**：五类端点样式严格映射（▶/⊣/○/▷+标签/虚线▶），
   核对器逐边检查 spec 类型与 SVG `data-type`+marker 一致；证据强度
   映射线宽并自动进图例。
3. **方向与布局**：非反馈有向边拓扑分层 + 区室带强约束（跨膜受体跨带、
   胞外配体不入胞质）+ 重心排序与交叉规避路由；布局本身即机制结构。
4. **图例与数据编码**：图例不从模板写，而从规格的实体/边实际用法
   **生成**——图例-图面-数据一致由构造保证，并由图例双向核对兜底。
5. **可编辑源文件与导出**：分层 SVG（`node:`/`edge:` id、文本不转曲、
   字体可替换）+ 五链探测导出 + 导出后像素检查 + 保源编辑器（结构保持
   校验 + 修改记录）。

**边界**：布局为确定性启发式（非力导向全局最优），个别复杂交叉如实记录；
不做统计计算；机制语义判断（哪句话算激活）由 Agent 完成，脚本验证三者
一致。这些边界使本方案区别于"让 LLM 直接写 SVG"的常规做法：可复核性
来自规格与门禁，而非模型自述。

## 失败分析与回归题集

`docs/failure_analysis.md` 记录基础 Agent 在本题上的十类高频失败模式、
对策与 21 个可复跑的合成验证用例（正例 5 类 + 负例 12 类 + 编辑模式 3 类
+ 草稿冒烟 1 类），构成最小回归 Benchmark；当前 21/21 全绿。

## 维护

版本 1.2（2026-12）：启发式规格草稿 draft_spec.py（加速 + 预算兜底，
全部引用逐字来自语料并带 `_draft` 标记）、可编辑性回路证明
prove_editability.py（副本上 改标签→再导出→像素检查，一键流水线末段
自动执行，editability_proof.json 随附交付）。
1.1：一键流水线 run_pipeline.py、CJK 字体逐字形核对、
导出像素检查、类型别名归一化、来源 sha256 版本留痕、图注溯源条。
1.0：机制规格 schema、确定性渲染器（区室约束布局 + 语义箭头 + 自动图例 +
对比度自适应标签）、探测链导出、保源编辑器、硬性门禁核对器、合成回归
题集。无外部配置文件；词表与样式约定集中在 `docs/drawing_spec.md` 与
`scripts/build_figure.py` 顶部常量。
