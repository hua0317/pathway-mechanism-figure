# 绘图规范（mechanism_spec.json 词表与图面约定）

本文件是 mechanism_spec.json 的完整约定。渲染器（build_figure.py）与核对器
（check_figure.py）都以此文件为准；三者保持一致是本 Skill 正确性的来源。

## 1. 实体分型（entity.type）

| type | 形状 | 用途与命名约定 |
|-|-|-|
| gene | 直角矩形，标签斜体 | 基因 / 转录本。人类基因全大写（HGNC），小鼠首字母大写 |
| protein | 圆角矩形 | 蛋白，非斜体；与同名基因区分（如 `TNFAIP3` 基因 vs `A20` 蛋白） |
| receptor | 圆角矩形（置于膜带时自动跨膜加高） | 膜受体；compartment 应为膜类区室 |
| complex | 双边矩形 | 蛋白复合物（如 IKK complex、NF-kB(RELA/p50)）；不得画成单一蛋白 |
| metabolite | 椭圆 | 小分子 / 代谢物 / 离子 |
| cell_type | 虚线大圆角容器 | 细胞类型或组织区域 |
| process | 胶囊形 | 生物学过程节点（如 apoptosis） |
| other | 直角矩形 | 以上不适用时 |

## 2. 相互作用语义（interaction.type → 图元映射，SBGN 风格）

| type | 线型 | 端点 marker | 额外要求 |
|-|-|-|-|
| activation | 实线 | 实心三角箭头 | — |
| inhibition | 实线 | T 形端（垂直短杠） | — |
| binding | 实线 | 空心圆点 | 结合 / 募集 / 组装；无方向证据的关系一律用此类 |
| modification | 实线 | 空心三角箭头 | 必须有 label（如 `pS32`、`Ub`、`Ac`、`Me`） |
| transport | 虚线 `7,4` | 实心三角箭头 | 跨区室转运 / 转位；label 建议写明去向 |

常见动词别名（activates / inhibits / recruits / sequesters /
phosphorylates / deubiquitination / translocates / secretion 等，完整表见
`scripts/common.py` 的 `EDGE_TYPE_ALIASES`）会被渲染与核对双侧一致地
归一化到上表五类，记 warning 而非 error；建议仍直接写五类规范名。
实体引用了未声明的区室时，渲染器自动在末尾追加该区室带并记 warning。

证据强度 `strength` → 线宽：strong 3.0 / moderate 2.0 / weak 1.2 /
putative 1.2 且虚线 `4,3`（可在 encoding.edge_width_by_strength /
edge_dash_putative 调整）。**任何强度与虚线约定都会自动进入图例**，不得
手写图例。

`feedback: true` 的边画成外侧回弧，用于负反馈 / 正反馈环。方向不明的关系：
用 binding 或标 putative，并在 uncertainties 说明——**禁止猜方向**。

## 3. 区室（compartments）

- `compartments[]` 自上而下定义画布分区；`kind: membrane` 的区室绘为双线膜带
  （高 60），`kind: space` 绘为浅色底带。
- 典型层级：extracellular → plasma_membrane → cytoplasm → nucleus；
  线粒体 / 内质网等按需插入。
- 实体的 `compartment` 必须引用已声明的区室 id；未声明的区室会被自动追加
  并在 layout warnings 中记录。
- 布局强约束：节点质心必在其区室带内（核对器检查）；膜类区室内的节点自动
  加高跨带。

## 4. 数据编码（encoding）

- `node_fill`：双色或三色发散色带，默认蓝-白-红 `#2166AC/#F7F7F7/#B2182B`
  （色盲安全），`domain` 为 [min, mid, max]；实体 `data.value` 线性插值。
  **value 必须在源数据或全文中逐字出现**（核对器逐数回查）。
- 深填充节点的标签与数值自动切换为白色（亮度阈值），保证可读。
- 无数据的实体为白底灰边。

## 5. 图面工程约定

- 画布默认 960×640，可按实体数加大；图例条自动附加在画布底部。
- 拓扑列由有向非反馈边的最长路径决定（配体 → 受体 → 胞内 → 核内自然成列）；
  同列同带内按邻居重心排序减少交叉；直线边若穿过第三方节点自动改走侧弧。
- SVG 分层：`layer-compartments` / `layer-edges` / `layer-nodes` /
  `layer-labels` / `layer-legend`；图元 id 为 `node:<实体id>`、
  `edge:<关系id>`、`band:<区室id>`、`legend:<类别>:<键>`。文本一律为真实
  `<text>`（不转曲），font-family 可在 canvas.font_family 声明替换。
- 导出：PNG 默认 300 dpi 等效、PDF 矢量；探测链 cairosvg → rsvg-convert →
  inkscape → chromium → matplotlib（回退重绘会在 export_report 中标注）。
  PNG 导出后必须做像素检查（宽高、非白像素占比、blank 判定；Pillow →
  matplotlib → 纯标准库解码三选一），结果写入 export_report.json 的
  pixel_inspection，空白图按 error 处理。
- 中文标签：默认建议拉丁标签；必须中文时在 font_family 声明 CJK 回退链
  （如 `Arial, 'Noto Sans CJK SC', sans-serif`），导出报告记录字体回退，
  出现缺字方块按 error 处理并回退拉丁标签。

## 6. 编辑模式（edits.json 操作词表）

| op | 参数 | 语义 |
|-|-|-|
| rename-label | match, value | 将内容为 match 的 `<text>` 改为 value（改基因名等） |
| set-fill | target, value | 改元素（或其组内形状）填充色 |
| set-stroke | target, value[, width] | 改描边色 / 线宽 |
| set-marker | target, value | 改边端点（必须与 spec 的语义表一致，否则核对报错） |
| move | target, dx, dy | 平移元素（translate 叠加，不改其余属性） |

编辑必须保源：未涉及的元素一字节不动；change_records.json 记录改前/改后；
未命中即失败。涉及科学语义的编辑（改标签、改端点）必须附 evidence。
