# SciKGQG 复现补充材料 / Reproduction supplement

## 本地重放 / Local replay

解压 `SciKGQG.zip` 后进入 `SciKGQG/`。Extract `SciKGQG.zip` and open `SciKGQG/`.

在本目录打开终端。需要 **Python 3.11+**。包内附冻结解析依赖 RDFLib 7.1.4 与 pyparsing 3.2.3，运行时无需安装、联网、访问知识图谱、加载模型或使用 GPU。

Open a terminal in this directory. Use **Python 3.11+**. The pinned parser dependencies are bundled. The replay runs without installation, network access, a knowledge graph endpoint, model weights, or a GPU.

```bash
python3 run_minimal_repro.py
```

1. **表 2 / Table 2.** 从冻结 SPARQL 构建 `sciqa:AQ0366` 的状态，逐项打印并核对 12 个顶层字段和嵌套值。The code builds the state from the frozen SPARQL and checks all 12 fields and nested values.
2. **拒绝修订 / Rejected revision.** 重放 `primekgqa:test:4352` 的真实初始复核响应，打印原候选、建议修订、词面告警集合和受控负例。原始与修订的告警集合均为空。存档响应的 `control_violates=false` 导致负例检查失败，`decide` 拒绝修订并保留原候选。The recorded response fails the controlled-negative check. The unchanged adjudicator rejects the revision and retains the original question.

成功时退出码为 0，末行显示 `PASS | GPU: 0 | LLM calls: 0`；任一固定结果校验失败时以非零退出。The script exits with status 0 on success and nonzero on a replay mismatch. See [VERIFICATION.md](VERIFICATION.md) for full output.

## 目录 / Files

| 路径 / Path | 内容 / Contents |
| --- | --- |
| [PROMPTS.md](PROMPTS.md) | 五阶段完整提示模板、用户载荷构造器、训练期模板编译指令与原路径行号 / Full prompt templates, payload builders, train-time compiler prompt and source locations |
| [RULES_AND_TEMPLATES.md](RULES_AND_TEMPLATES.md) | 13 条启用表达规则、2 组地理策略、7 条两折模板检验记录（含 6 条启用） / 13 enabled rules, two geographic policies, seven cross-fit records with six enabled |
| `assets/` | 规则、模板及两组地理策略的冻结 JSON / Byte-identical frozen JSON assets |
| [examples/sciqa_AQ0366.json](examples/sciqa_AQ0366.json) | 真实表 2 输入、存档问句和 12 维预期状态 / Frozen Table 2 input, archived question and expected state |
| [examples/decide_rejection.json](examples/decide_rejection.json) | 真实复核原始响应、受控负例裁决和预期保留问句 / Archived review response, decision and retained question |
| `src/` | 查询解析、状态构建、词面检查、响应解析和裁决代码，含解析器依赖 / Query parser, state builder, lexical checks, response decoder, adjudicator and parser dependencies |
| [run_minimal_repro.py](run_minimal_repro.py) | 两例最小离线运行入口 / Minimal entry point for both offline cases |
| [VERIFICATION.md](VERIFICATION.md) | 本地与 ZIP 解压复测记录 / Workspace and ZIP extraction verification logs |

## 来源与范围 / Provenance and scope

表 2 输入与状态取自 `experiments/science_ablation_strict_20261105/runs/seed42_full/adaptive.jsonl`。拒绝案例取自 `experiments/science_agent_20261031/runs/predictions/confirm_scientific_agent_8.jsonl` 的确认实验，该案例与表 2 分属不同轨迹。案例 JSON 标明源记录行号和指纹。重放会重新构建复核消息并核对存档消息 SHA-256，再把存档的原始响应传给 `decide`。两条实验线的 `decide` 函数源码相同。

The Table 2 fixture comes from the full pipeline's seed-42 archive. The independent rejection fixture comes from a confirmation run. Each fixture gives the source row and hash. The runner rebuilds the review messages, checks their archived SHA-256, and submits the recorded response to the same adjudicator used by both runs. The check covers state construction and the rejection decision. Full model generation and aggregate evaluation are outside the replay's scope.

冻结资产中的第七条程序模板（PrimeKGQA）未通过准入门槛。包内保留其实际分数和禁用状态。The seventh program record fails cross-fit admission. Its scores and disabled flag are preserved in the bundle.

依赖源码位于 `src/vendor/`，许可证见 [RDFLib](src/vendor/rdflib-7.1.4.dist-info/LICENSE) 与 [pyparsing](src/vendor/pyparsing-3.2.3.dist-info/LICENSE)。分发副本省略了上游联系人邮箱，保留版权声明。The bundled sources are in `src/vendor/`. The distributed copies omit upstream contact email addresses and retain copyright notices.

核心移植保留 `scientific_state.py` 全文件，`querygraph.py` 移除原目录定位，解析逻辑原样保留。其他三个模块逐字提取实际重放使用的函数。The portable core keeps the frozen state module and parser logic verbatim. The runner locates the bundled dependencies, and the other three modules contain the original functions used by the replay.
