# 实测记录 / Verification

运行环境为 `Python 3.12.3`。来源核对包括返修稿表 2、冻结资产清单和源码段落。以下记录给出两次重放的完整标准输出，标准错误均为空。

## 本地 / Workspace replay

```bash
python3 run_minimal_repro.py
```

Exit code: `0`

```text
[1/2] Table 2 | sciqa:AQ0366
  MATCH parse_status = "parsed"
  MATCH query_type = "SelectQuery"
  MATCH target_variables = ["?paper", "?paper_lbl"]
  MATCH target_roles = {"?paper": ["subject"], "?paper_lbl": ["object"]}
  MATCH operators = ["BGP", "Builtin_STR", "Distinct", "Filter", "Project", "RelationalExpression", "SelectQuery"]
  MATCH features = {"ask": false, "count": false, "ranking": false, "optional": false, "measurement": false, "association": false, "relation_target": false, "ontology_only": false}
  MATCH literals = ["SciCite"]
  MATCH predicates = ["<http://orkg.org/orkg/predicate/HAS_BENCHMARK>", "<http://orkg.org/orkg/predicate/HAS_DATASET>", "<http://orkg.org/orkg/predicate/P31>", "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>", "<http://www.w3.org/2000/01/rdf-schema#label>"]
  MATCH obligations = [{"id": "target", "kind": "target_role", "source": "query", "quote": "SELECT DISTINCT ?paper ?paper_lbl", "values": ["?paper", "?paper_lbl"], "roles": {"?paper": ["subject"], "?paper_lbl": ["object"]}}, {"id": "constraint_4", "kind": "scope", "source": "query", "quote": "FILTER (str(?dataset_lbl) = \"SciCite\")"}]
  MATCH active_rules = ["target_role", "memory_is_not_evidence", "scope", "scientific_context"]
  MATCH signature = {"domain": "sciqa", "query_type": "SelectQuery", "roles": ["object", "subject"], "operators": ["BGP", "Builtin_STR", "Distinct", "Filter", "Project", "RelationalExpression", "SelectQuery"]}
  MATCH limits = ["No KG execution proof is available.", "Answer previews may be incomplete.", "Original query/evidence outranks all retrieved examples."]
  PASS | 12/12 fields match frozen Table 2.
[2/2] Archived initial review | primekgqa:test:4352
  Original: What are the diseases associated with auxin binding and the expression of endonucleolytic cleaveage between SSU-rRNA and LSU-rRNA of tetracistronic rRNA transcript (SSU-rRNA, LSU-rRNA, 4.5S-rRNA, 5S-rRNA)?
  Proposed: What are the diseases associated with auxin binding and the expression of endonucleolytic cleaveage between SSU-rRNA and LSU-rRNA of tetracistronic rRNA transcript (SSU-rRNA, LSU-rRNA, 4.5S-rRNA, 5S-RNA)?
  Issue: relation_strength | source=qg_evidence | exact quote=True
  Lexical warnings before: []
  Lexical warnings after:  []
  Newly introduced warnings: []
  Controlled negative: What are the diseases proven to cause auxin binding and the expression of endonucleolytic cleaveage between SSU-rRNA and LSU-rRNA of tetracistronic rRNA transcript (SSU-rRNA, LSU-rRNA, 4.5S-rRNA, 5S-rRNA)?
  Control source quote: auxin binding — is associated with — tibial adamantinoma
  Review control_violates=false | control_pass=false
  Rejection reason: ungrounded_or_failed_control_or_new_error (controlled negative failed)
  Retained: What are the diseases associated with auxin binding and the expression of endonucleolytic cleaveage between SSU-rRNA and LSU-rRNA of tetracistronic rRNA transcript (SSU-rRNA, LSU-rRNA, 4.5S-rRNA, 5S-rRNA)?
  PASS | accepted=false, original retained.
PASS | GPU: 0 | LLM calls: 0
```

## ZIP 解压与重放 / ZIP extraction and replay

```bash
tmp_dir=$(mktemp -d)
unzip -q SciKGQG.zip -d "$tmp_dir"
cd "$tmp_dir/SciKGQG" && python3 run_minimal_repro.py
```

Exit code: `0`

```text
[1/2] Table 2 | sciqa:AQ0366
  MATCH parse_status = "parsed"
  MATCH query_type = "SelectQuery"
  MATCH target_variables = ["?paper", "?paper_lbl"]
  MATCH target_roles = {"?paper": ["subject"], "?paper_lbl": ["object"]}
  MATCH operators = ["BGP", "Builtin_STR", "Distinct", "Filter", "Project", "RelationalExpression", "SelectQuery"]
  MATCH features = {"ask": false, "count": false, "ranking": false, "optional": false, "measurement": false, "association": false, "relation_target": false, "ontology_only": false}
  MATCH literals = ["SciCite"]
  MATCH predicates = ["<http://orkg.org/orkg/predicate/HAS_BENCHMARK>", "<http://orkg.org/orkg/predicate/HAS_DATASET>", "<http://orkg.org/orkg/predicate/P31>", "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>", "<http://www.w3.org/2000/01/rdf-schema#label>"]
  MATCH obligations = [{"id": "target", "kind": "target_role", "source": "query", "quote": "SELECT DISTINCT ?paper ?paper_lbl", "values": ["?paper", "?paper_lbl"], "roles": {"?paper": ["subject"], "?paper_lbl": ["object"]}}, {"id": "constraint_4", "kind": "scope", "source": "query", "quote": "FILTER (str(?dataset_lbl) = \"SciCite\")"}]
  MATCH active_rules = ["target_role", "memory_is_not_evidence", "scope", "scientific_context"]
  MATCH signature = {"domain": "sciqa", "query_type": "SelectQuery", "roles": ["object", "subject"], "operators": ["BGP", "Builtin_STR", "Distinct", "Filter", "Project", "RelationalExpression", "SelectQuery"]}
  MATCH limits = ["No KG execution proof is available.", "Answer previews may be incomplete.", "Original query/evidence outranks all retrieved examples."]
  PASS | 12/12 fields match frozen Table 2.
[2/2] Archived initial review | primekgqa:test:4352
  Original: What are the diseases associated with auxin binding and the expression of endonucleolytic cleaveage between SSU-rRNA and LSU-rRNA of tetracistronic rRNA transcript (SSU-rRNA, LSU-rRNA, 4.5S-rRNA, 5S-rRNA)?
  Proposed: What are the diseases associated with auxin binding and the expression of endonucleolytic cleaveage between SSU-rRNA and LSU-rRNA of tetracistronic rRNA transcript (SSU-rRNA, LSU-rRNA, 4.5S-rRNA, 5S-RNA)?
  Issue: relation_strength | source=qg_evidence | exact quote=True
  Lexical warnings before: []
  Lexical warnings after:  []
  Newly introduced warnings: []
  Controlled negative: What are the diseases proven to cause auxin binding and the expression of endonucleolytic cleaveage between SSU-rRNA and LSU-rRNA of tetracistronic rRNA transcript (SSU-rRNA, LSU-rRNA, 4.5S-rRNA, 5S-rRNA)?
  Control source quote: auxin binding — is associated with — tibial adamantinoma
  Review control_violates=false | control_pass=false
  Rejection reason: ungrounded_or_failed_control_or_new_error (controlled negative failed)
  Retained: What are the diseases associated with auxin binding and the expression of endonucleolytic cleaveage between SSU-rRNA and LSU-rRNA of tetracistronic rRNA transcript (SSU-rRNA, LSU-rRNA, 4.5S-rRNA, 5S-rRNA)?
  PASS | accepted=false, original retained.
PASS | GPU: 0 | LLM calls: 0
```

## 额外核对 / Additional checks

- 解压命令退出码 `0`，标准输出和标准错误为空。
- 解压后从相同目录以 `python3 -I -S run_minimal_repro.py` 再运行，退出码 `0`，输出逐字一致。
- 打包后再次校验 ZIP 中每个文件的 CRC 与内容，并用包含本记录的最终 ZIP 重新解压重放，输出逐字一致。

```text
Table 2 paper-to-archived-fixture equality: 12/12
Frozen asset hashes match project inventory: 4/4
Frozen core definitions are identical: 13/13
Prompt documentation matches frozen source excerpts: 43/43
Bundled dependency files extracted: 151
```
