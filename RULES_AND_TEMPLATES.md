# 表达规则、地理策略与程序化模板 / Rules and templates

适用配置为冻结的 `seed42_full`。语料规模为 606 条（SciQA 256、PrimeKGQA 251、GeoQuestions 99）。资产为源文件的逐字节副本。表中保留原始规则 ID、原文与支持数。

## 13 条启用的领域表达规则 / Enabled domain wording rules

`experiments/science_agent_20261031_v6/scripts/prepare.py:main` 按领域及活动规则汇总不同训练源组，启用门槛为 **≥3 个独立源组**。推理时 `agent.py:Memory.guarded_rules` 仅返回启用、同域且出现在当前状态 `active_rules` 中的规则；状态激活条件见 [scientific_state.py](src/scientific_state.py)。同一规则 ID 在不同领域分别计数。全局 `RULES` 还供 `decide` 核验诊断标签。

| # | 领域 / Domain | 规则 ID | 独立支持组 | 提示原文 / Verbatim instruction |
| ---: | --- | --- | ---: | --- |
| 1 | `geoquestions1089` | `comparison` | 34 | A highest/lowest result requires the corresponding ranking, metric and comparison population. A count is not a list. Preserve threshold direction and units. |
| 2 | `geoquestions1089` | `measurement` | 8 | Preserve the requested scientific property and any stated unit or reference state. Do not invent experimental conditions, measurement units or provenance absent from the input. |
| 3 | `geoquestions1089` | `memory_is_not_evidence` | 96 | Examples explain how to ask a question. Their organisms, chemicals, cities, measurements and answers are never evidence about this instance. |
| 4 | `geoquestions1089` | `scope` | 73 | Preserve conjunction, alternatives, negation and comparison scope. OPTIONAL metadata must not become a mandatory scientific condition. |
| 5 | `geoquestions1089` | `target_role` | 96 | Ask for exactly the projected scientific object or relation, not its answer value. Entity labels accompanying identifiers are presentation fields, not additional scientific targets. |
| 6 | `primekgqa` | `memory_is_not_evidence` | 202 | Examples explain how to ask a question. Their organisms, chemicals, cities, measurements and answers are never evidence about this instance. |
| 7 | `primekgqa` | `relation_strength` | 148 | Keep relation direction and evidence strength. An association, interaction or expression observation does not establish causality, treatment efficacy or mechanism. |
| 8 | `primekgqa` | `target_role` | 202 | Ask for exactly the projected scientific object or relation, not its answer value. Entity labels accompanying identifiers are presentation fields, not additional scientific targets. |
| 9 | `sciqa` | `comparison` | 86 | A highest/lowest result requires the corresponding ranking, metric and comparison population. A count is not a list. Preserve threshold direction and units. |
| 10 | `sciqa` | `memory_is_not_evidence` | 254 | Examples explain how to ask a question. Their organisms, chemicals, cities, measurements and answers are never evidence about this instance. |
| 11 | `sciqa` | `scientific_context` | 254 | Preserve the research dataset, task, metric, method and experimental comparison named by the query; do not substitute one for another. |
| 12 | `sciqa` | `scope` | 246 | Preserve conjunction, alternatives, negation and comparison scope. OPTIONAL metadata must not become a mandatory scientific condition. |
| 13 | `sciqa` | `target_role` | 254 | Ask for exactly the projected scientific object or relation, not its answer value. Entity labels accompanying identifiers are presentation fields, not additional scientific targets. |

## 两组地理训练措辞策略 / Two geographic wording policies

| 策略 / Policy | 冻结训练统计 | 启用阈值 | 推理适用条件 |
| --- | --- | --- | --- |
| `touch → border`；`touches → borders` | 独立支持组 8，`border` 7，`touch` 0 | 独立组 ≥5，`border > touch`，`border/n ≥0.75` | 仅用于已成功编译且含 `touches` 的 GeoQuestions 空间程序。已知实体标签含 `touch` 或 `touches` 则跳过。只替换相关词形，保留原限定语。 |
| `above → north of`，`below → south of`，`(to the) right of → east of`，`(to the) left of → west of` | 独立支持组 12，方位词组 12，位置词组 0 | 独立组 ≥5，方位词组数严格大于位置词组数，方位词组占比 ≥0.75 | 从源空间程序确认对应方向，且原词之后匹配已知实体表述，可含冠词。若实体名含 `above/below/left/right` 则跳过。保留论元顺序和其他词。 |

第一组训练与改写见 `experiments/science_spatial_train_wording_20261103/scripts/evaluate.py:fit,rewrite`。第二组见 `experiments/science_spatial_direction_wording_20261103/scripts/train_audit.py:main` 和 `scripts/evaluate.py:rewrite`。两组支持证据随资产提供。严格 `post` 阶段由 `stage.py:postprocess` 加载冻结策略，完整经验池下启用，缺经验、经验池小于 606 或留域时关闭。

## 7 条两折检验记录 / Seven two-fold evaluation records

**冻结配置核对。** 返修稿写作口径为 “7 个准入模板”。与公开材料清单 SHA-256 一致的冻结库实际包含 **7 条评估记录，其中 6 条启用（均为 SciQA）**。PrimeKGQA 的唯一记录支持组数为 7，但折外 ROUGE-L 及增益低于阈值，资产字段为 `enabled=false`。下表逐条保留真实状态，分数使用 0–1 尺度。完整键和原精度见 [program_memory.json](assets/program_memory.json)。

**阈值。** `experiments/science_agent_20261031_v6/scripts/program_memory.py:experience_schema,portable_template,render` 处理查询结构键、槽位绑定和实现约束。冻结资产由同目录 `synthesize_programs.py:run` 生成，结合训练问句归纳与训练期模型编译（14 次调用，无验证或测试使用）。训练候选须通过槽位绑定与词面告警筛选。驱动按源组哈希划分两折，要求独立支持组 ≥6，每折拟合及留出样本各 ≥2。模型候选限前 3 个，长度 3–700 字符，须有槽位标记、只用允许槽位并覆盖全部必需槽位，实例化后无词面告警。程序准入要求折外合并 ROUGE-L ≥0.45、相对冻结 Direct Prompt 的折外合并 BLEU-4/ROUGE-L 平均增益 ≥0.005、两折各自增益均 ≥−0.01。运行期 `Programs.propose` 复查启用状态、训练源组隔离、槽位与词面告警。

| 键前缀 | 领域 | 支持组 | 折 0 拟合/留出 | 折 1 拟合/留出 | 折外 ROUGE-L | 折外平均增益 | 最低单折增益 | 启用 | 原始模板 / Verbatim template |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `1fb6d81e415c` | sciqa | 34 | 20/14 | 14/20 | 0.717499 | +0.268469 | +0.266612 | 是 / Yes | `Can you list the metrics used to evaluate models on the @@S0@@ dataset?` |
| `20e121f13f92` | sciqa | 34 | 16/18 | 18/16 | 0.663322 | +0.212447 | +0.203972 | 是 / Yes | `What is the top benchmark score and its metric on the @@S0@@ dataset?` |
| `4dd61889a1b5` | sciqa | 55 | 27/28 | 28/27 | 0.593659 | +0.303899 | +0.232107 | 是 / Yes | `List the code links in papers that use the @@S0@@ model in any benchmark?` |
| `becf298e7359` | sciqa | 46 | 15/31 | 31/15 | 0.596025 | +0.179964 | +0.040606 | 是 / Yes | `What is the name of the top performing model in terms of @@S0@@ score when benchmarked on the @@S1@@ dataset?` |
| `ea3ad0e5296f` | sciqa | 33 | 16/18 | 18/16 | 0.791373 | +0.447331 | +0.421658 | 是 / Yes | `What are the models that have been benchmarked on the @@S0@@ dataset?` |
| `f0e043fa548a` | primekgqa | 7 | 3/4 | 4/3 | 0.401249 | -0.059948 | -0.122081 | 否 / No | `What is the association between @@S0@@ and the expression of @@S1@@?` |
| `f16d2e98e4ee` | sciqa | 32 | 16/17 | 17/16 | 0.528195 | +0.268035 | +0.246429 | 是 / Yes | `Give me a list of research papers along with their titles and IDs, that have performed benchmarks on the @@S0@@ dataset?` |

## 冻结资产指纹 / Frozen asset fingerprints

这些 SHA-256 与项目快照中的 `configs/runtime_assets.json` 对应记录一致。

| 包内文件 | 项目相对来源 | SHA-256 |
| --- | --- | --- |
| [guarded_rules.json](assets/guarded_rules.json) | `experiments/science_agent_20261031_v6/data/guarded_rules.json` | `282348e71481f10715f07743db840ebf4e701fe996ec1693563424474fa69cf5` |
| [program_memory.json](assets/program_memory.json) | `experiments/science_agent_20261031_v6/data/program_memory.json` | `bc57bc5343d09cd21acee91c651a11136382576bc521a49d9bd0267babc63e1e` |
| [geo_border_policy.json](assets/geo_border_policy.json) | `experiments/science_spatial_train_wording_20261103/reports/train_policy.json` | `bf3035355bc5d3aef680f08dba5cfd92961e35453c6f2e77381f0ee51e8d8a67` |
| [geo_direction_policy.json](assets/geo_direction_policy.json) | `experiments/science_spatial_direction_wording_20261103/reports/train_audit.json` | `a02bf87bf71c002d4490509dce9aacf75a1d9eef118da38dbc418206a8a967dd` |
