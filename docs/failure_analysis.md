# 失败模式分析与本 Skill 的对策

对照题目指出的基础 Agent 高频失败（"画得像却不对"），逐条给出本 Skill 的
确定性对策及对应的机器核对项。文末给出可复跑的回归题集。

## 失败模式 → 对策 → 核对

1. **名词平铺、随意连线**：把输入句子的名词摆一圈、连线不区分语义。
   对策：实体/边必须先进入 mechanism_spec.json 并选择受控词表中的类型；
   未声明类型的实体/边无法通过 schema 检查。
   核对：schema（类型词表）、coverage（图面元素与规格一一对应）。

2. **激活与抑制不分、修饰无标注**。
   对策：五类相互作用映射为五种端点样式（语义表，见 drawing_spec.md）；
   modification 必须带修饰标签。
   核对：semantics（marker/线型/标签与类型逐边一致，不一致即 error）。

3. **上下游方向颠倒、反馈环缺失**。
   对策：方向只能来自材料证据；有向边参与拓扑分层，列序即方向；
   feedback 边强制回弧。无方向证据的关系只允许 binding/putative。
   核对：semantics（方向与 data-type 一致）、evidence（方向依据的逐字
   引用必须命中原文）。

4. **跨膜受体画进膜内、区室错位**。
   对策：区室带布局强约束——膜类区室绘为双线膜带，膜实体自动跨带，
   其余节点按声明区室落带。
   核对：compartment（节点质心出带即 error）。

5. **图例缺失或与图面不一致**。
   对策：图例不手写——由渲染器从解析后的规格与实际用法自动生成，
   一致性由构造保证。
   核对：legend（用到的每类视觉变量必须有条目，每条目必须被使用，
   双向检查）。

6. **只出位图、没有可编辑源文件**。
   对策：主交付为分层 SVG（layer-* + node:/edge: id + 真实 <text>），
   PNG/PDF 只是导出件。
   核对：readability（缺层、无 <text> 即 error）、exports（导出必须
   真实存在且记录工具/DPI）。

7. **图上数值找不到来源**。
   对策：数值只许来自源数据/全文，且逐字出现。
   核对：numbers（图面每个数字回查语料，缺失即 error）。

8. **基因/蛋白同名混淆、复合物画成单蛋白**。
   对策：实体分型词表 + 命名规范检查（基因全大写斜体），同标签多实体
   必报 warning 并要求人工确认。
   核对：schema（重复标签、基因大小写 warning）。

9. **过程不可复核**。
   对策：全链路留痕——mechanism_spec.json（逐字证据）、layout.json、
   spec_resolved.json、check_report.json、export_report.json、
   change_records.json（编辑模式）全部随 result.json 交付。

10. **失败后无法定位或静默成功**。
    对策：extract_case 先写诚实 stub result.json；核对为硬性门禁，
    未通过则 status=partial 并列出剩余 errors，绝不假装成功。

## 回归题集（scripts/selfcheck.py，可复跑）

合成 EGF→ERK 通路夹具（含膜受体、修饰、转运、负反馈、表达量编码）：

- 正例：完整合规规格通过 build + check（exit 0，status=pass）。
- 负例 12 类，逐类断言被对应检查捕获（exit 1）：
  证据引用不在原文、缺 source_file、非法相互作用类型、边端点未知实体、
  实体 id 重复、图面数值不在语料、SVG 节点被删（覆盖）、箭头端点被改
  （语义）、节点移出区室带、图例条目被删、导出失败报告、
  数字子串误过（'2.1' 不得匹配语料 '21.5'）。
- 容错正例 4 类：PDF 断行连字符引用（de-\nphosphorylates）逐字通过；
  数值格式容差（'1.50' 匹配语料 '1.5'）通过；相互作用类型别名
  （recruits/phosphorylates）双侧归一化记 warning 通过；未声明区室
  自动追加带并记 warning 通过。
- 编辑模式 3 类：合法 rename-label 应用且结构保持、缺文件拒绝、
  无匹配操作拒绝。
- 草稿冒烟 1 类：启发式 draft_spec 从夹具语料挖掘的规格经 build+check
  全门通过（引用逐字性由构造保证）。

当前状态：21/21 全绿（2026-12-03 本地复跑）。
