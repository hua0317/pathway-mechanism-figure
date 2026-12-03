---
name: pathway-mechanism-figure
description: >-
  生物机制图与通路图生成与编辑，绘图与核对分离：从固定案例材料（论文 PDF/机制文字、源数据、
  既有图源文件）中提取生物实体、相互作用、区室与数据编码，写成带逐字证据定位的
  mechanism_spec.json，再由确定性脚本完成区室约束布局、相互作用语义箭头映射（激活/抑制/
  结合/修饰/转运可区分）、图例-图面-数据三者一致性生成、分层可编辑 SVG 输出与 PNG/PDF
  导出，最后由独立核对脚本做硬性门禁（实体/边覆盖、证据逐字命中、图例自洽、区室位置、
  数字溯源）。也支持对既有 SVG 做保源编辑（改标签/配色/边样式，其余元素保持不变）并留
  修改记录。适用于“画通路图”“画机制示意图”“按材料编辑这张图”“给机制图配图例”等指令。
  Use for biological mechanism/pathway figure generation and source-preserving editing with
  entity-relation grounding, interaction-semantics arrow mapping, compartment-constrained
  layout, legend-figure-data consistency, editable layered SVG plus PNG/PDF export, and a
  deterministic verification gate.
---

# 生物机制图与通路图（绘图与核对分离）

## 用途与触发条件

当任务提供固定科研材料（机制相关论文/文字、源数据表、既有图源文件）并要求完成**生物
机制图、通路图、信号转导示意图的生成或编辑**时使用本 Skill。核心方法：**先把机制写成
结构化规格，再确定性渲染，最后机器核对**——图上的每个实体、每条边、每个数值都必须
来自规格，规格里的每条都必须带材料中的逐字证据；布局、箭头、图例、导出由脚本完成，
核对由独立脚本完成，与绘制分离。目标对应本题评分的四件事：

- **实体画对**：基因/蛋白/复合物/代谢物/细胞类型/区室分型不混用，命名以材料与权威
  惯例（人类基因全大写斜体、蛋白非斜体）为准，复合物与家族成员不合并。
- **关系画准**：激活、抑制、结合、修饰、转运映射为五种可区分端点样式（见
  `docs/drawing_spec.md` 的语义表），证据强度用线宽/线型编码且必须进图例。
- **方向与位置对**：通路方向由材料决定（配体→受体→胞内→核内），区室成员关系由布局
  强约束（跨膜受体横跨膜带，胞外配体不得画进胞质），反馈环以回弧表示。
- **可复核可再导出**：每个图元带 `node:<实体ID>` / `edge:<关系ID>` 的 SVG id，图例由
  同一规格自动生成（图例-图面-数据三者一致由构造保证），分层 SVG 可直接改标签重导出。

## 输入与运行环境约定

- 案例输入：`/input/case.json` 与 `/input/task.md`；材料在 `/input/` 下（用脚本递归
  清点，不要凭文件名猜测内容——实际文件是事实依据）。
- 工作目录 `/app/work`；最终交付 `/app/output/result.json`（必须）及其引用的全部产物
  （SVG 源文件、PNG/PDF 导出件、规格、核对报告、修改记录）。
- 本 Skill 脚本位于 SKILL.md 同级 `scripts/`（评测平台上为 `/skills/weekly-skill/`，
  下文记作 `$SK`）。脚本仅用 Python 3 标准库；PDF 文本按 pdftotext → PyMuPDF → pypdf
  顺序探测；SVG 导出按 cairosvg → rsvg-convert → inkscape → chromium → matplotlib
  顺序探测，全部缺失时如实记录，不假装已导出。
- 预算约定：extract_case.py 会立即写一份诚实的 partial `result.json`；此后任何阶段
  失败都要让 `result.json` 反映真实状态。先完成单幅主图闭环，再改进细节。

## 标准流程

### 快速路径（先照此跑通，再按需读细节）

预算有限（64 次模型调用 / 900 秒）。全流程只需 **5 条命令**，中间文件全部就绪：

```bash
SK=/skills/weekly-skill
# 1) 解析案例（立即写诚实 stub result.json + spec/answers 骨架）
python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output \
    --answers /app/work/answers.json --spec /app/work/mechanism_spec.json
# 2) 你来做的事（唯一需要科学判断的一步）：阅读 parsed/fulltext_*.md 与
#    workorder_*.json，把 /app/work/mechanism_spec.json 填成完整规格（见第 2 步）。
#    可先用启发式草稿加速（逐条审校后再用，不要直接交付草稿）：
#    python $SK/scripts/draft_spec.py --parsed /app/work/parsed \
#        --out /app/work/spec_draft.json
# 3) 一条命令跑完 渲染→导出→门禁→content_map（退出码即门禁结果）
python $SK/scripts/run_pipeline.py --spec /app/work/mechanism_spec.json \
    --parsed /app/work/parsed --figure-dir /app/work/figure \
    --check-dir /app/work/check
# 4) 门禁非 0 时按 check_report.json 的 errors 逐条修 spec 后重跑上一条；
#    最多修 2 轮，仍不过则以 status=partial 交付并列出剩余 errors
# 5) 填 answers.json 的 result 字段（骨架已按契约预填）并组装交付
python $SK/scripts/build_result.py --case /input/case.json \
    --answers /app/work/answers.json --outdir /app/output \
    --include /app/work/figure/figure.svg --include /app/work/figure/figure.png \
    --include /app/work/figure/figure.pdf --include /app/work/mechanism_spec.json \
    --include /app/work/content_map.json \
    --include /app/work/check/check_report.json \
    --include /app/work/figure/export_report.json \
    --include /app/work/figure/change_records.json \
    --include /app/work/figure/editability_proof.json
```

**预算纪律**：脚本调用之外，你的模型调用应主要用于第 2 步（阅读材料 + 写规格）。
门禁修复不超过 2 轮；剩余时间不足 5 分钟时，立即跳到第 5 步按当前真实状态交付，
不要卡在修图上。

### 0. 读题

读 `/input/task.md` 与 `/input/case.json`：记录 `case_id`、`output_contract` 全部字段、
要求的图类型（机制图/通路图/流程图/图编辑）、目标导出格式与尺寸、图面约束（配色、
语言、面板数）。若 `/input/`（或其 `artifacts/` 子目录）含 `figure-workorder.json`
等 workorder 文件，它是对图面的正式工单，必须逐条阅读——extract_case.py 会把它
转存到 `parsed/workorder_*.json`。任务说明、workorder 与材料冲突时以实际材料为准，
冲突写入 `uncertainties`。

### 1. 解析案例（一条命令）

```bash
python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output \
    --answers /app/work/answers.json --spec /app/work/mechanism_spec.json
```

`--output` 立即写诚实 stub `result.json`（契约字段为 null、状态 partial）；
`--answers` 预生成答案骨架；`--spec` 预生成机制规格骨架（结构就位，你只填内容）。

先读 `/app/work/parsed/summary.json`：确认材料清单、各材料角色（机制来源/源数据/
既有图源文件）、建议模式（generate/edit）、后端与全部警告。产物：

- `materials.json`：全部输入文件及角色猜测；逐个确认。
- `fulltext_*.md`：每份机制来源的全文，含 `<!-- pN -->` 页码标记，证据定位以此为准。
- `datafiles.json`：源数据文件（CSV/TSV/JSON）的列名与前几行，数据编码据此设计。
- `sources.json`：检测到的既有可编辑图源（SVG/drawio/XML）；存在时进入编辑模式。

### 2. 写机制规格（绘制前必须完成，本 Skill 的核心）

**阅读策略**：按摘要 → 图题注 → 结果/机制段落 → 方法 的顺序选读 `fulltext_*.md`
（有 `<!-- pN -->` 页码标记可跳读），其余位置用关键词定位后只读上下文，不要从头
顺序通读。源数据看 `datafiles.json` 的列名与样例行即可，数值在图上出现时再回查原文。

按 `/app/work/mechanism_spec.json` 骨架填写（schema 与全部字段约定见
`docs/drawing_spec.md`）。**引用保真规则**（违反即被门禁判 error）：

- `quote` 必须从 `parsed/fulltext_*.md`（或 case_fields）**复制**，不要凭阅读
  记忆重写；长度 5–25 个词；不得加省略号或改动标点；PDF 断行连字符
  （phosphoryla- tion）与连字（ﬁ/ﬂ）已被归一化容错，但措辞本身必须逐字。
- `source_file` 必须等于 `parsed/materials.json` 中某个文件的名字（basename，
  如 `Smith2023.pdf`）；写错名字同样判 error。

字段填写：

- `entities[]`：每个生物实体一条：`id`（短横线小写）、`label`（图面文字）、`type`
  （gene|protein|complex|receptor|metabolite|cell_type|process|other）、`compartment`
  （引用 `compartments[]` 的 id）、可选 `data`（数值编码，如 logFC、显著性）。
  **每条必须带** `evidence`：`{source_file, locator, quote}`，`quote` 为材料中逐字
  片段（核对脚本会做逐字命中检查，找不到即 error）。
- `interactions[]`：每条相互作用一条：`source`/`target` 为实体 id，`type` ∈
  activation|inhibition|binding|modification|transport（动词别名如 activates /
  recruits 会被双侧一致归一化并记 warning，仍建议写规范名），
  `label`（如磷酸化位点）、
  `strength`（strong|moderate|weak|putative，映射线宽/线型）、`direction_evidence`
  （方向依据），同样必须带逐字 `evidence`。材料未明说方向时：不允许猜方向——
  设为 binding/undirected 并在 `uncertainties` 说明，或标 `"putative"`。
- `compartments[]`：区室自上而下排序（如 extracellular → plasma_membrane →
  cytoplasm → nucleus）；膜类型区室自动绘为双线膜带，膜上实体自动跨带。
- `feedback[]`：在 interactions 中标 `"feedback": true` 的边自动画成回弧。
- `encoding`：颜色/线宽/节点大小编码声明（哪列数据、色带、阈值）；**图例由脚本从
  本声明与实体/边实际用法自动生成，不要手写图例**，这是图例-图面-数据一致性的来源。
- `canvas`/`title`/`notes`：画布与标题（标题不得含材料外论断）。

材料不足以支撑某实体或某条边时：删除它，或标注 `"evidence_status": "inferred"` 并
记入 `uncertainties`。**不得**新增材料外的实体、关系、数值或命名。

**启发式草稿（可选加速 + 兜底）**：`draft_spec.py` 从 parsed 语料保守挖掘草稿
（全大写基因/蛋白 token、角色词、双实体+触发动词句、否定句跳过），全部引用
逐字来自语料、带 `_draft` 标记。用它时**必须逐条审校**：删错边、修正实体类型
与区室、补缺失主线——草稿只解决"从哪开始"，机制判断由你完成。预算耗尽时草稿
可作为兜底交付，但须在 notes 与 `uncertainties` 如实声明为未审校草稿。

最小规格示例（照此形状填写即可，不必另开模板文件）：

```json
{"title": "TNF-NFkB signaling",
 "canvas": {"width": 980, "font_family": "Arial, Helvetica, sans-serif"},
 "compartments": [{"id": "extracellular", "label": "Extracellular"},
                  {"id": "plasma_membrane", "label": "Plasma membrane",
                   "kind": "membrane"},
                  {"id": "cytoplasm", "label": "Cytoplasm"}],
 "entities": [{"id": "tnf", "label": "TNF", "type": "protein",
               "compartment": "extracellular",
               "data": {"value": "2.10", "metric": "log2FC"},
               "evidence": {"source_file": "paper.pdf", "locator": "para 1",
                            "quote": "TNF binds TNFR1 at the cell surface"}}],
 "interactions": [{"id": "e1", "source": "tnf", "target": "tnfr1",
                   "type": "binding", "strength": "strong",
                   "evidence": {"source_file": "paper.pdf", "locator": "para 1",
                                "quote": "TNF binds TNFR1 at the cell surface"}}],
 "encoding": {"node_fill": {"field": "log2FC", "domain": [-2.5, 0, 2.5],
              "colors": ["#2166AC", "#F7F7F7", "#B2182B"]}}}
```

### 3. 生成与导出（一条命令，可重复）

> 快速路径已用 `run_pipeline.py` 把本步与第 4 步合并为一条命令；分开执行的场景
> （如只改样式重渲染、分面板多图）再用下面的单步命令。

```bash
python $SK/scripts/build_figure.py --spec /app/work/mechanism_spec.json \
    --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure.svg \
    --outdir /app/work/figure --formats png,pdf
```

`build_figure.py` 确定性地产出：

- `figure.svg`：分层（layer-compartments / layer-edges / layer-nodes /
  layer-labels / layer-legend），每图元带 `node:<id>` / `edge:<id>`，文本为真实
  `<text>`（不转曲），字体族可替换。
- `layout.json`：全部几何与样式解析结果（核对与编辑共用）。
- `spec_resolved.json`：解析后的规格快照——**冻结它即冻结重复运行一致性**：同一
  案例重复运行必须产出相同的实体集、边集、图例项与分区结构（措辞级差异只允许
  出现在自由文本 notes 中）。

`export_figure.py` 按探测链导出 PNG（默认 300 dpi 等效）与 PDF，写
`export_report.json`（每种格式：工具、尺寸、DPI、字体回退、成功与否），并对
PNG 做**像素检查**（`pixel_inspection`：宽高、非白像素占比、是否空白——执行
契约要求导出后 inspect pixels；空白图会在第 4 步被判 error）。探测链全失败时
如实记录失败原因，**不得**把 SVG 改名冒充 PNG/PDF。

**分面板与多图**：任务要求多面板或多张图时，不要塞进一张图——为每个面板写一份
独立 spec（`mechanism_spec_<panel>.json`），分别运行 build/export/check（用
`--svg-name figure_<panel>.svg` 与独立 `--outdir`，如
`/app/work/figure_<panel>/`）；result 的契约字段描述主图，其余面板文件全部
`--include` 进 `/app/output/` 并在 `content_map` 与 notes 中说明面板划分依据。

### 3E. 编辑模式（材料含既有图源文件或 task.md 要求改图时）

`extract_case.py` 在 `sources.json` 中列出检测到的可编辑源（SVG/drawio/XML）。编辑
一律走“保源编辑”：按 `templates/edits.json` 写 `/app/work/edits.json`（rename-label /
set-fill / set-stroke / set-marker / move 等操作，每条带理由与证据），然后：

```bash
python $SK/scripts/edit_svg.py --source <既有图.svg> --edits /app/work/edits.json \
    --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure_edited.svg \
    --outdir /app/work/figure --formats png,pdf
```

脚本只改指定元素，其余元素保持原样；`change_records.json` 逐条记录改前/改后/是否
命中（未命中即 error 并说明）。编辑分两种子模式：

- **A. 在本 Skill 生成图上编辑（优先）**：先按第 2–3 步从材料生成规范图，再把任务
  要求的修改（改标签、改配色、改端点）作为 edits 应用在生成图上；核对走完整门禁
  （`--svg` 指向 figure_edited.svg，`--layout` 用生成时的 layout.json，另加
  `--change-records`）。**改端点/改语义时必须同步改 spec**，否则语义检查会拦住
  （这是特性：图面不得与规格矛盾）。
- **B. 直接编辑外部 SVG**（任务明确要求保留原图布局时）：外部图没有 node:/edge:
  结构，核对用 `--svg-level basic`（跳过覆盖/图例/语义/区室/数值组，保留 spec
  证据、SVG 可解析、文本可编辑、导出与编辑记录检查），并在 `uncertainties` 说明
  “原图为外部来源，未重建语义结构，图面科学内容以编辑记录与原文核对为准”。

既有图只有位图（PNG/PDF）而无源文件时：按材料内容重绘为可编辑 SVG（回到第 2 步），
并在 `uncertainties` 明确说明“原图无可编辑源，按可见内容重绘，细节以重绘为准”。

### 4. 机器核对（必须通过，硬性门禁）

```bash
python $SK/scripts/check_figure.py --spec /app/work/mechanism_spec.json \
    --svg /app/work/figure/figure.svg --layout /app/work/figure/layout.json \
    --parsed /app/work/parsed --export-report /app/work/figure/export_report.json \
    --outdir /app/work/check
# 编辑模式 A：--svg 指向 figure_edited.svg，另加 \
#   --change-records /app/work/figure/change_records.json
# 编辑模式 B（外部 SVG）：省略 --layout，加 --svg-level basic 与 \
#   --change-records /app/work/figure/change_records.json
```

核对项（error / warning 两级，**存在任何 error 时退出码为 1**）：

- **证据逐字命中**：每个实体/边的 `evidence.quote` 必须在对应来源全文中逐字找到
  （空白归一化后）；`evidence_status=inferred` 的条目豁免但必须在 uncertainties 登记。
- **覆盖**：规格中每个实体在 SVG 中有且仅有一个 `node:<id>`，每条边有 `edge:<id>`；
  反向亦检查（SVG 里不允许出现规格之外的节点/边）。
- **图例自洽**：图面用到的每种端点样式、线型、线宽、填充色、节点形状都必须在
  layer-legend 中有对应条目；图例中每条目必须真的被图面使用。
- **语义-样式一致**：activation→实心三角箭头、inhibition→T 形端、binding→空心圆点、
  modification→空心三角箭头+修饰标签、transport→虚线实心箭头；与
  `docs/drawing_spec.md` 语义表不一致即 error。
- **区室与方向**：节点质心落在其声明区室带内（膜实体必须与膜带相交）；边方向与
  声明一致；feedback 边为回弧。
- **数值溯源**：图面出现的每个数字（表达量、显著性、时间点等）必须在源数据或来源
  全文中出现；找不到即 error。
- **可读性与可编辑**：标签不超出画布、无空标签、无重复标签引发的歧义、字体族已
  声明、SVG 可解析且文本为 `<text>` 元素、非 ASCII 标签字符逐字形可被字体链
  覆盖（缺字即 error，matplotlib 缺失时降级为 warning）；导出件存在且尺寸/分辨率
  与报告一致。
- **命名规范（warning 级）**：人类基因应全大写斜体、蛋白非斜体；同一标签用于多个
  实体、基因/蛋白同名未区分时给 warning，无法消除的写入 `human_confirm`。

**门禁规则：`status: pass`（退出码 0）才允许把图稿写入 `result.json` 的 `result`
字段并复制到 `/app/output/`。** 未通过：修复后重跑 build_figure → check_figure；
预算耗尽仍无法通过时，`result.json` 保持 `status: partial`，在 `uncertainties`
如实列出剩余 errors，绝不把未通过核对的图稿当作正式结果。

### 4.5 重复运行一致性（可靠性要求）

同一案例多次运行必须产出**相同的实体集、边集、图例项与分区结构**：以
`spec_resolved.json` 为唯一事实来源，渲染阶段不得新增内容；以 check_report 的
`stats`（实体数/边数/图例项数/区室数）为一致性指纹，两次运行必须一致。可随时用
`python $SK/scripts/selfcheck.py` 复跑内置合成回归题集（正例通过 + 12 类负例
全部检出 + 编辑模式 3 类，退出码正确），确认渲染与核对脚本本身行为稳定。

### 5. 组装结果

先生成内容映射与来源/修改记录（契约要求的 content_map 与 change record）：

```bash
python $SK/scripts/build_content_map.py --spec /app/work/mechanism_spec.json \
    --figure-dir /app/work/figure --out /app/work/content_map.json \
    --export-report /app/work/figure/export_report.json \
    --parsed /app/work/parsed \
    --check-report /app/work/check/check_report.json \
    --change-records-out /app/work/figure/change_records.json
# 编辑模式：--edit-records 指向 edit_svg 的 change_records.json（不再生成模式记录）
```

（run_pipeline.py 已自动携带 --parsed；content_map 含每个图元的来源定位与
全部来源文件的 sha256 版本留痕。）

再在 `/app/work/answers.json` 骨架上填充 `result`。契约字段（本题 interface
example 给出的字段名）按此指引填写：

- `editable_source`：SVG 源文件说明（分层、node:/edge: id、文本不转曲），文件本体
  用 `--include` 随附；
- `export_artifact`：PNG/PDF 说明（工具、DPI、像素检查结论），报告随附；
- `content_map`：`"@file:/app/work/content_map.json"`（图元→来源逐条映射）；
- `compliance_checks`：`"@file:/app/work/check/check_report.json"`；
- `exceptions`：异常/限制说明列表（材料缺失、无法判断、导出降级等；无则 `[]`），
  与 `uncertainties` 保持一致。

`evidence` 放关键图元（核心边、关键定位、数据编码）的来源定位。**长文本不要手工
嵌进 JSON**，用 `@file:` 引用由脚本内联：

```bash
python $SK/scripts/build_result.py --case /input/case.json \
    --answers /app/work/answers.json --outdir /app/output \
    --include /app/work/figure/figure.svg --include /app/work/figure/figure.png \
    --include /app/work/figure/figure.pdf --include /app/work/mechanism_spec.json \
    --include /app/work/content_map.json \
    --include /app/work/check/check_report.json \
    --include /app/work/figure/export_report.json \
    --include /app/work/figure/change_records.json \
    --include /app/work/figure/editability_proof.json
```

契约字段会同时写入 result.json 顶层与 `result` 对象（评审两种读法都兼容）。
（编辑模式把 figure.svg 换成 figure_edited.svg，change_records.json 为编辑记录。）
最后按 `templates/checklist.md` 逐项自查。

## 异常处置

- **材料无方向信息**：相关边用 binding/undirected 或标 putative，写入
  `uncertainties`；不得猜上下游。
- **同名基因与蛋白**：拆成两个实体（type 区分、label 按规范区分斜体），或合并为一
  个实体但在 notes 说明；歧义写入 `human_confirm`。
- **输入数据与图示要求矛盾**（如 task.md 让画上调而数据显示下调）：以源数据为准，
  冲突写入 `uncertainties`，不迎合错误要求。
- **实体过多图面不可读**（>40 实体或任一区室 >12）：按材料中的主线/支线拆成
  多份 spec 分面板渲染（见第 3 步“分面板与多图”），或省略
  evidence_status=inferred 的次要实体并说明。
- **字体缺失/中文乱码**：label 默认拉丁字符；必须用中文时在 `canvas.font_family`
  声明 CJK 回退链，导出报告会记录字体回退结果；出现豆腐块按 error 处理并改回拉丁
  标签。
- **导出失败**：记录探测链每步结果；全部失败时交付 SVG + export_report（含失败
  原因），status 记 partial。
- **预算紧张**：优先级 (1) extract_case + stub result，(2) 机制规格主线实体与边，
  (3) build/export/check 闭环，(4) 细节修饰与复核清单。

## 本 Skill 不做什么

- 不做统计分析与显著性计算（数值一律来自源数据，不重新计算）。
- 不设计实验、不写论文正文；图注以外不产出散文。
- 不生成材料之外的实体、关系、数值；不把未通过核对的图稿记为成功。
- 不含任何预制答案；每次运行只处理当次案例实际提供的材料。

## 文件清单

- `scripts/extract_case.py`：案例清点 + 机制来源全文/源数据/既有图源提取 + stub
  result.json + 规格骨架。
- `scripts/build_figure.py`：机制规格 → 区室约束布局 → 分层可编辑 SVG（语义箭头、
  自动图例、数据编码）。
- `scripts/export_figure.py`：SVG → PNG/PDF 探测链导出（cairosvg → rsvg-convert →
  inkscape → chromium → matplotlib），写 export_report.json。
- `scripts/edit_svg.py`：既有 SVG 保源编辑（指定元素级修改，其余不变），写
  change_records.json。
- `scripts/check_figure.py`：硬性门禁核对（证据命中、覆盖、图例自洽、语义-样式、
  区室方向、数值溯源、可读可编辑、字体逐字形覆盖），error 时退出码为 1。
- `scripts/fonts.py`：CJK 感知字体回退链与逐字形覆盖检查（matplotlib 可用时）。
- `scripts/selfcheck.py`：内置合成回归题集（正例 5 类 + 负例 12 类 + 编辑模式
  3 类，共 20 例）。
- `scripts/run_pipeline.py`：一键流水线（渲染→导出→门禁→content_map→可编辑性
  回路证明），退出码即门禁结果，各阶段留痕 pipeline_report.json。
- `scripts/draft_spec.py`：启发式规格草稿（加速与兜底；输出带 `_draft` 标记，
  必须审校后交付）。
- `scripts/prove_editability.py`：在副本上完成 改标签→再导出→像素检查 的
  回路证明（editability_proof.json），佐证源文件可编辑可再导出。
- `scripts/build_content_map.py`：content_map.json（图元→来源映射）与生成模式
  来源/修改记录。
- `scripts/build_result.py`：按 output_contract 组装 result.json（契约字段同时
  写入顶层与 result 对象）。
- `scripts/pixels.py`：导出 PNG 像素检查（Pillow → matplotlib → 纯标准库 PNG
  解码）。
- `scripts/common.py`：JSON/文本读写工具。
- `templates/mechanism_spec.json`、`templates/edits.json`、`templates/checklist.md`：
  规格骨架、编辑操作骨架、交稿自查清单。
- `docs/drawing_spec.md`：绘图规范（实体分型、语义箭头表、区室约定、命名规则、
  配色与数据编码、导出参数）。
- `docs/failure_analysis.md`：基础 Agent 在本题上的高频失败模式、对策与回归题集。
- `examples/minimal_example.md`：最小调用示例（示意输出，非正式案例结果）。
- `README.md`：使用与方法说明（依赖、调用步骤、适用范围、限制）。
