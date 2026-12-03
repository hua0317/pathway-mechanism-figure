# 交稿自查清单（生物机制图与通路图）

逐项核对；任何一项答“否”都必须先修复或在 result.json 的 uncertainties 中如实说明。

## 实体与命名

- [ ] 每个实体都能用 `parsed/` 中全文的一段逐字引用支撑（证据命中检查全过）。
- [ ] 基因 / 蛋白 / 复合物 / 代谢物 / 细胞类型分型正确，未把复合物画成单一蛋白、
      未把家族成员混为一谈。
- [ ] 人类基因全大写斜体、蛋白非斜体；同名基因与蛋白已区分或已记录人工确认。
- [ ] 图面无材料之外的实体、数值或命名。

## 相互作用与方向

- [ ] 激活 / 抑制 / 结合 / 修饰 / 转运五类在图面上可区分，并与语义表一致。
- [ ] 每条有向边的方向都有材料依据；材料未明说方向的边未猜方向（binding 或
      putative + uncertainties）。
- [ ] 修饰边带修饰标签（如 pS32 / Ub）；转运边为虚线。
- [ ] 反馈环标 feedback 并画成回弧。

## 区室与布局

- [ ] 每个节点在其声明的区室带内；膜蛋白跨膜带；胞外配体在胞外。
- [ ] 标签无重叠、无出界；数据节点数值在节点内且可读。
- [ ] 图例覆盖图面实际使用的全部形状、端点、线宽、线型与填充编码，且无多余条目。

## 数据编码

- [ ] 图上每个数字都能在源数据或全文中逐字找到（numbers 检查全过）。
- [ ] 颜色 / 线宽 / 大小与 encoding 声明一致；色带 domain 与数据范围匹配。

## 交付与复核

- [ ] check_figure.py 退出码 0、status=pass；warnings 已逐条处理或登记。
- [ ] figure.svg 分层、含 node:/edge: id、文本为 <text> 可编辑。
- [ ] PNG/PDF 导出真实存在，export_report.json 记录工具与 DPI；PNG 像素检查
      非空白（blank=false）；失败已如实说明。
- [ ] content_map.json 覆盖全部图元（实体+边）的来源定位。
- [ ] change_records.json 就位：生成模式为来源记录，编辑模式全部 applied 且
      structure_preserved=true。
- [ ] result.json 覆盖 output_contract 全部字段（顶层与 result 对象一致），
      case_id 正确，status 诚实，exceptions 与 uncertainties 一致。
- [ ] evidence / sources / uncertainties / human_confirm 与图面一致。
