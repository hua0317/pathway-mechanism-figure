# 最小调用示例（示意输出，非正式案例结果）

> 本示例使用**合成夹具**演示完整接口与流程；所有"输出"均为示意，不冒充
> 任何正式案例的评测结果。同一夹具内置于 `scripts/selfcheck.py`，可复跑。

## 1. 示例输入

`/input/case.json`（节选；字段名取自本题公开的 interface example）：

```json
{"case_id": "demo-egf-erk",
 "output_contract": ["case_id", "status", "editable_source",
                     "export_artifact", "content_map",
                     "compliance_checks", "exceptions"]}
```

`/input/task.md`：依据所给机制文字绘制 EGF-ERK 通路图，交付可编辑 SVG 与
PNG/PDF。

`/input/paper.pdf` 的机制文字（提取后存于 `parsed/fulltext_1.md`）：

> EGF binds the EGFR receptor at the plasma membrane and activates RAS.
> RAS activates RAF kinase. RAF phosphorylates MEK on Ser218. …
> DUSP6 inhibits ERK by dephosphorylation, forming a negative feedback loop.
> Expression values: EGFR log2FC 1.5, ERK log2FC 2.0.

## 2. 调用步骤

```bash
SK=/skills/weekly-skill    # 本地为本仓库根目录

python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output \
    --answers /app/work/answers.json --spec /app/work/mechanism_spec.json

# Agent 阅读 parsed/fulltext_1.md，按 templates/mechanism_spec.json 填规格：
# 9 个实体（EGF/EGFR/RAS/RAF/MEK/ERK/ELK1/FOS/DUSP6，各带 type、compartment、
# 逐字 evidence）、8 条边（binding/activation/modification pS218/transport/
# inhibition+feedback）、4 个区室（胞外→膜→胞质→核）、log2FC 发散色带。

python $SK/scripts/build_figure.py --spec /app/work/mechanism_spec.json \
    --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure.svg \
    --outdir /app/work/figure --formats png,pdf
python $SK/scripts/check_figure.py --spec /app/work/mechanism_spec.json \
    --svg /app/work/figure/figure.svg --layout /app/work/figure/layout.json \
    --parsed /app/work/parsed \
    --export-report /app/work/figure/export_report.json \
    --outdir /app/work/check
python $SK/scripts/build_content_map.py --spec /app/work/mechanism_spec.json \
    --figure-dir /app/work/figure --out /app/work/content_map.json \
    --export-report /app/work/figure/export_report.json \
    --check-report /app/work/check/check_report.json \
    --change-records-out /app/work/figure/change_records.json
python $SK/scripts/build_result.py --case /input/case.json \
    --answers /app/work/answers.json --outdir /app/output \
    --include /app/work/figure/figure.svg --include /app/work/figure/figure.png \
    --include /app/work/figure/figure.pdf \
    --include /app/work/mechanism_spec.json \
    --include /app/work/content_map.json \
    --include /app/work/check/check_report.json \
    --include /app/work/figure/export_report.json \
    --include /app/work/figure/change_records.json
```

## 3. 示意输出（示例）

`check_report.json`（示意）：

```json
{"status": "pass", "errors": [], "warnings": [],
 "stats": {"n_entities": 9, "n_interactions": 8, "n_bands": 4,
           "n_legend_entries": 11, "n_inferred_items": 0,
           "n_numbers_verified": 3}}
```

图面结构（文字描述，示意）：胞外带 EGF（红底白字 1.5 色阶）；膜带 EGFR
跨膜；胞质列 RAS→RAF→MEK→ERK 沿拓扑列排开，RAF→MEK 边为空心箭头加
"pS218" 标签；ERK→ELK1 为虚线转位边入核；DUSP6→ERK 为 T 形端抑制回弧；
底部图例条含 3 种节点形状、5 种端点样式、2 级线宽、log2FC 色带
（-2..2）与虚线说明。

`result.json`（节选，示意）：`status: success`，`result.editable_source`
指向分层 SVG，`result.exports` 记录 PNG(300dpi)/PDF 与所用工具，
`uncertainties: []`。

## 4. 编辑模式最小示例

既有 `figure.svg` 需把受体标签改为 HGNC 全称：

```json
[{"op": "rename-label", "match": "EGFR", "value": "EGFR/HER1",
  "reason": "task requires alias display",
  "evidence": {"source_file": "paper.pdf", "locator": "p1",
               "quote": "EGF binds the EGFR receptor"}}]
```

```bash
python $SK/scripts/edit_svg.py --source /input/figure.svg \
    --edits /app/work/edits.json --outdir /app/work/figure
# change_records.json: ops_applied=1, structure_preserved=true（示意）
```
