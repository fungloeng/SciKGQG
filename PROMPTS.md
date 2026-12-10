# 完整提示词模板 / Complete prompt templates

适用配置为严格流水线 `seed42_full`（`science=true`、`memory=true`、606 条训练记录）。以下代码块逐段摘自冻结源码。每段标注项目相对路径、源文件行号及函数或常量。系统消息、用户 JSON 构造、可选文字和消息调用均保留源码原文。训练示例与当前输入由构造器按样本填充。

Scope: the frozen full pipeline. The Python excerpts preserve the full system text and the user-payload construction. Source paths are relative to the original project. The offline replay runs the deterministic code in `src/`, using stored model output only for the rejection case.

| 阶段 / Stage | 模型请求 / Model requests |
| --- | --- |
| `adaptive` | 展开或紧凑生成。带词面告警的展开结果可试紧凑路径；符合条件的紧凑候选可进入初始复核。 |
| `router` | 对齐输入走生成、读回、裁决；合格程序模板走读回、裁决；其余沿用当前候选。 |
| `external` | 可编译目标走遮蔽实体生成和盲源读回。 |
| `prime` | 符合程序约束的 PrimeKGQA 查询走一次生成，整句文法读回由程序执行。 |
| `post` | 确定性改写，零条模型消息。 |

`scientific_state.build` 在进入生成前构建状态，零条模型消息。表 2 状态构建与样本见 [README.md](README.md)。表达规则、地域措辞及模板见 [RULES_AND_TEMPLATES.md](RULES_AND_TEMPLATES.md)。

## 消息封装 / Message serialization

构造器使用 `common.js`。完整配置经 `stage.ContextEngine.call` 调用 `strict_components.clean_messages` 后进入冻结引擎。引擎按 tokenizer 聊天模板拼接，关闭 thinking；输入预算为 8,192 tokens。展开与紧凑路径先缩减示例，必要时缩减超长证据。后三个模型阶段只缩减训练示例，超预算输入返回错误。

`experiments/science_agent_20261031_v6/scripts/common.py:12–12` · `js`

```python
def js(x): return json.dumps(x, ensure_ascii=False, sort_keys=True)
```

`experiments/science_ablation_strict_20261105/scripts/stage.py:18–23` · `ContextEngine`

```python
class ContextEngine:
 def __init__(self,engine,cfg):self.engine=engine;self.cfg=cfg;self.__dict__.update({k:v for k,v in engine.__dict__.items() if k not in self.__dict__})
 def call(self,messages,max_new=256):
  from strict_components import clean_messages
  messages=clean_messages(messages,self.cfg)
  return self.engine.call(messages,max_new=max_new)
```

`experiments/science_ablation_strict_20261105/scripts/strict_components.py:31–54` · `clean_messages`

```python
def clean_messages(messages,cfg):
 messages=json.loads(json.dumps(messages))
 def clean(x):
  if isinstance(x,dict):
   out={}
   for k,v in x.items():
    if not cfg['memory'] and k in MEMORY_KEYS:
     assert not v,('Nonempty disabled memory payload',k)
     continue
    if not cfg['science']:assert k not in SCIENCE_KEYS,('Disabled science payload',k)
    out[k]=clean(v)
   return out
  if isinstance(x,list):return [clean(v) for v in x if cfg['memory'] or v!='memory_is_not_evidence']
  if isinstance(x,str) and not cfg['memory']:
   for phrase in MEMORY_SENTENCES:x=x.replace(phrase,'')
  return x
 for packet in messages:
  packet[0]['content']=clean(packet[0]['content'])
  payload=json.loads(packet[1]['content']);payload=clean(payload)
  packet[1]['content']=json.dumps(payload,ensure_ascii=False)
  if not cfg['memory']:
   assert not re.search(r'\b(examples?|templates?|train(?:ing)?|memory)\b',packet[0]['content'],re.I),packet[0]['content']
 if ACTIVE is not None:ACTIVE['model_packets_checked']+=len(messages)
 return messages
```

## 1. Adaptive · 初始生成与复核 / Initial generation and review



`experiments/science_agent_20261031_v6/scripts/agent.py:10–13` · `SYSTEM`

```python
SYSTEM=('Generate one concise English scientific question whose answer is the target of the supplied query/evidence. '
 'Use ordinary research language, not a query execution instruction. Preserve the requested entity or relation, scientific conditions, quantifiers and comparison scope. '
 'Do not give the answer. Do not import entities or facts from examples. The answer preview may be incomplete. '
 'Return only JSON {"question":"..."}, with the question field first. No analysis or explanation.')
```

`experiments/science_agent_20261031_v6/scripts/agent.py:42–54` · `generate_messages`

```python
def generate_messages(r,variant,memory):
 structured=variant.startswith('state') or variant.startswith('scientific_agent')
 k=0 if variant in ['direct_json','state_0'] else 8 if variant.endswith('_8') else 4
 selected=memory.retrieve(r,k,structured)
 examples=[]
 for x in selected:
  examples.append(dict(query=x['input']['query'][:2200],evidence=x['input']['qg_evidence'][:900],question=x['question']))
 payload=dict(source=dict(r['input']),answer_preview_is_not_necessarily_exhaustive=True,train_examples=examples)
 if structured:
  s=r['science_state'];payload['scientific_obligations']={key:s[key] for key in ['query_type','target_variables','target_roles','features','obligations','limits']}
  payload['guarded_rule_memory']=memory.guarded_rules(r)
  payload['instruction']='Privately plan the target and scientific constraints. Use the shortest natural question that retains them. Examples supply style, never instance facts. Do not enumerate RDF identifiers, UNBOUND values or implementation metadata unless the scientific target itself asks for them.'
 return [dict(role='system',content=SYSTEM),dict(role='user',content=js(payload))],selected
```

`experiments/science_agent_20261031_v6/scripts/agent.py:56–68` · `review_messages`

```python
def review_messages(r,draft,scientific):
 payload=dict(source=dict(r['input']),draft_question=draft)
 if scientific:
  payload['scientific_obligations']=r['science_state'];payload['controlled_negative']=mutation(r,draft)
  instruction=('Act as a scientific falsifier. Check the draft against the current source, not any past example. '
   'Look for a wrong answer role, unsupported causal/mechanistic strength, changed measurement/unit/condition, lost comparison population or quantifier. '
   'If there is no supported semantic error, copy the draft exactly. Do not rewrite just for style. '
   'A changed question requires at most2 issues, each with rule, source (query or qg_evidence), an exact nonempty source quote, and a precise diagnosis. '
   'When a controlled_negative is given, separately decide whether it violates the source; do not use it as a replacement. '
   'Return JSON {"question":"final question","issues":[{"rule":"target_role","source":"query","quote":"exact source text","diagnosis":"..."}],"control_violates":true}. Question first; keep all fields short.')
 else:
  instruction='Review the draft against the query and scientific evidence. Correct any errors while preserving its answer target. Keep it concise and natural. Return only JSON {"question":"final question"}.'
 return [dict(role='system',content=instruction),dict(role='user',content=js(payload))]
```

`experiments/science_agent_20261031_v6/scripts/adaptive_agent.py:20–28` · `expanded_run`

```python
def expanded_run(engine,rows,memory,scoped_ontology=False):
 prompts=[];examples=[]
 for r in rows:
  ms,items=generate_messages(r,'state_8',memory)
  if scoped_ontology and not r['input']['query']:
   payload=json.loads(ms[1]['content']);payload['evidence_scope']='The released ontology record is a partial source. Missing annotation does not establish biological nonexistence; scope absence questions to this record. The intended question may not be uniquely recoverable from an answer preview alone.';ms[1]['content']=js(payload)
  prompts.append(ms);examples.append(items)
 raws,traces=engine.call(prompts,max_new=256)
 return [dict(id=r['id'],dataset=r['dataset'],group=r['group'],split=r['split'],variant='expanded_state_8',question=question(raw),draft=question(raw),trace=[t],calls=1,input_tokens=t['input_tokens'],output_tokens=t['output_tokens'],memory_ids=[x['id'] for x in ex],lexical_issues=lexical_issues(r,question(raw)),backbone=engine.path) for r,raw,t,ex in zip(rows,raws,traces,examples)]
```

`experiments/science_agent_20261031_v6/scripts/adaptive_agent.py:44–68` · `run_batch`

```python
def run_batch(engine,rows,mode,memory,selection):
 grouped={};caps={}
 for i,r in enumerate(rows):
  if mode=='adaptive_science':skill,cap=route(r,memory);caps[i]=cap
  elif mode=='matched_context':skill=selection['control_by_source'].get(r['dataset'],selection['default_control'])
  else:skill='direct_json'
  grouped.setdefault(skill,[]).append(i)
 result=[None]*len(rows)
 for skill,indices in grouped.items():
  batch=[rows[i] for i in indices]
  if skill=='expanded_state_8':xs=expanded_run(engine,batch,memory,scoped_ontology=mode=='adaptive_science')
  else:xs=compact_run(engine,batch,skill,memory)
  for i,x in zip(indices,xs):result[i]=x
 indices=[i for i,x in enumerate(result) if mode=='adaptive_science' and x['variant']=='expanded_state_8' and lexical_issues(rows[i],x['question'])]
 if indices:
  fallbacks=compact_run(engine,[rows[i] for i in indices],'scientific_compact_16',memory)
  for i,fallback in zip(indices,fallbacks):
   x=result[i];x['fallback_called']=True
   if len(lexical_issues(rows[i],fallback['question']))<len(lexical_issues(rows[i],x['question'])):x['question']=fallback['question'];x['fallback_selected']=True
   x['trace']+=fallback['trace'];x['calls']+=fallback['calls'];x['input_tokens']+=fallback['input_tokens'];x['output_tokens']+=fallback['output_tokens']
 if mode in ['adaptive_science','matched_context']:result=[bind_source(r,x) for r,x in zip(rows,result)]
 for i,x in enumerate(result):
  x['context_action']=x['variant'];x['variant']=mode;x['source_capabilities']=caps.get(i);x['lexical_issues']=lexical_issues(rows[i],x['question'])
  if mode=='adaptive_science':x['unresolved_projected_edge_labels']=missing_bindings(rows[i],x['question'])
 return result
```

`experiments/science_agent_20261031_v6/scripts/compact_agent.py:29–46` · `scientific_view`

```python
def scientific_view(r):
 s=r['science_state'];q=r['input']['query'];view=dict(target_role='relation' if s['features']['relation_target'] else 'boolean' if s['features']['ask'] else 'count' if s['features']['count'] else 'scientific_object_or_value',intent=infer(r),features=s['features'])
 roles={x for vs in s['target_roles'].values() for x in vs}
 if 'predicate' in roles and (roles-{'predicate'}):view['target_role']='mixed_RDF_resource'
 if q and s['parse_status']!='parsed':view['target_role']='unverified_query_target'
 if r['dataset']=='primekgqa':
  triples=TRIPLE.findall(q);facts=[x.split(' — ') for x in r['input']['qg_evidence'].splitlines() if x.strip()]
  if triples and len(triples)==len(facts) and all(len(x)==3 for x in facts):
   targets=set(s['target_variables']);masked=[]
   for tr,labels in zip(triples,facts):
    row=[]
    for token,label in zip(tr,labels):row.append('?ANSWER_RELATION' if token in targets and view['target_role']=='relation' else '?ANSWER_RESOURCE' if token in targets and view['target_role']=='mixed_RDF_resource' else '?ANSWER_ENTITY' if token in targets else label if not token.startswith('?') else token)
    masked.append(row)
   view['source_aligned_answer_masked_facts']=masked
   view['qualification']='Aligned released fact order; no KG execution or external biological type inference. Grounded context remains available in original source.'
 view['conditions']=[x['quote'] for x in s['obligations'] if x['id']!='target'][:10]
 view['original_query_authoritative']=True;view['summary_may_be_incomplete']=True
 return view
```

`experiments/science_agent_20261031_v6/scripts/compact_agent.py:63–93` · `messages`

```python
def messages(r,variant,memory):
 structured=variant=='scientific_compact_16';k=0 if variant=='direct_json' else 8 if variant=='rag_8' else 16
 selected=memory.choose(r,structured or variant=='labeled_compact_16',k) if k else []
 examples=[]
 for x in selected:
  if structured:
   examples.append(dict(scientific_problem=scientific_view(x),evidence=x['input']['qg_evidence'][:600],answer_preview=x['input']['answer_preview'][:300],question=x['question'],status='Train language example, not current-instance evidence; labels may be noisy.'))
  elif variant in ['flat_compact_16','labeled_compact_16']:
   query=re.sub(r'\s+',' ',x['input']['query']).strip()
   query=re.sub(r'<https://zitniklab.hms.harvard.edu/projects/PrimeKG/node/([^>]+)>',r'node:\1',query)
   query=re.sub(r'<https://zitniklab.hms.harvard.edu/projects/PrimeKG/vocab/([^>]+)>',r'relation:\1',query)
   ex=dict(query=query,evidence=x['input']['qg_evidence'][:600],answer_preview=x['input']['answer_preview'][:300],question=x['question'])
   if variant=='labeled_compact_16':
    view=scientific_view(x);ex['query_target']=dict(target_role=view['target_role'],masked_facts=view.get('source_aligned_answer_masked_facts'),conditions=view['conditions'])
   examples.append(ex)
  else:examples.append(dict(query=x['input']['query'][:2200],evidence=x['input']['qg_evidence'][:900],question=x['question']))
 payload=dict(source=dict(r['input']),train_examples=examples,answer_preview_is_not_necessarily_exhaustive=True)
 if variant=='labeled_compact_16':
  view=scientific_view(r);payload['query_target']=dict(target_role=view['target_role'],masked_facts=view.get('source_aligned_answer_masked_facts'),conditions=view['conditions'])
 bindings={}
 if structured:
  payload['current_scientific_problem']=scientific_view(r)
  payload['guarded_rules']=memory.guarded_rules(r)
  program=memory.programs.propose(r)
  if program:payload['transfer_qualified_question_program']=dict(program,usage='A train-group-qualified candidate, not current scientific evidence. Reuse only if every current target and qualification fits.')
  payload['instruction']='Use the scientific target, masked fact bindings and conditions to ask a concise natural question. Examples supply reusable language and logical patterns, not new facts. Prefer current-source evidence to a train question. Do not confuse a relationship with an entity, or scientific observations with RDF metadata columns.'
  sc=schema(r)
  if sc:bindings={k:v for k,v in sc['bindings'].items() if v.startswith(('InChI=','InChIKey=')) or len(v)>100 and re.search(r'[/=()\[\]]',v)}
  if bindings:
   payload['read_only_identifier_slots']=bindings;payload['instruction']+=' Output [[S0]], [[S1]], etc. for these supplied identifiers so the tool restores their exact spelling.'
 return [dict(role='system',content=SYSTEM),dict(role='user',content=js(payload))],selected,bindings
```

`experiments/science_agent_20261031_v6/scripts/compact_agent.py:95–112` · `run_batch`

```python
def run_batch(engine,rows,variant,memory):
 prompts=[];metadata=[]
 for r in rows:
  ms,ex,b=messages(r,variant,memory);prompts.append(ms);metadata.append((ex,b))
 raws,usage=engine.call(prompts,max_new=256);drafts=[]
 for raw,(_,b) in zip(raws,metadata):
  q=question(raw)
  if any(k not in b for k in re.findall(r'\[\[(S\d+)\]\]',q)):q=''
  else:q=re.sub(r'\[\[(S\d+)\]\]',lambda m:b[m.group(1)],q)
  drafts.append(q)
 outputs=list(drafts);reviews=[None]*len(rows);traces=[[x] for x in usage]
 # A real, bounded repair action is triggered only by a concrete target/strength/
 # ranking alarm. Both compact controls allow one review call, with different rules.
 indices=[i for i,(r,q) in enumerate(zip(rows,drafts)) if lexical_issues(r,q)] if variant.endswith('_16') else []
 if indices:
  raw2,usage2=engine.call([review_messages(rows[i],drafts[i],variant=='scientific_compact_16') for i in indices],max_new=320)
  for i,raw,u in zip(indices,raw2,usage2):outputs[i],reviews[i]=decide(rows[i],drafts[i],raw,variant=='scientific_compact_16');traces[i].append(u)
 return [dict(id=r['id'],dataset=r['dataset'],group=r['group'],split=r['split'],variant=variant,question=q,draft=d,review=v,science_state=r['science_state'],scientific_problem=scientific_view(r) if variant=='scientific_compact_16' else None,memory_ids=[x['id'] for x in ex],identifier_slots=b,trace=ts,calls=len(ts),input_tokens=sum(t['input_tokens'] for t in ts),output_tokens=sum(t['output_tokens'] for t in ts),lexical_issues=lexical_issues(r,q),backbone=engine.path) for r,q,d,v,(ex,b),ts in zip(rows,outputs,drafts,reviews,metadata,traces)]
```

`experiments/science_agent_20261031_v6/scripts/scientific_intent.py:5–30` · `infer`

```python
def infer(record):
 q=record['input']['query'];state=record['science_state'];text=unquote(q)
 intent=dict(kind='scientific_relation_or_entity',certainty='query_derived' if q else 'underspecified',warnings=[])
 if not q:
  intent.update(kind='ontology_evidence_question',certainty='target_not_uniquely_recoverable_from_answer_only',warnings=['Scope any absence claim to the supplied ontology record. Multiple scientifically valid questions may share this answer.'])
  return intent
 if 'os:has' in q:
  properties=list(dict.fromkeys(re.findall(r'os:has([A-Z][A-Za-z0-9]*)',q)))
  properties=[p for p in properties if p not in ['Identifier','Provenance','ReferenceState']]
  intent.update(kind='chemical_property_observation',properties=properties,representation_fields='value, unit, identifier label, provenance and optional reference-state fields can describe one observation, not separate scientific questions',warnings=['Preserve any mandatory value/unit/reference-state filter. Optional metadata is not an invented experimental condition.','Use an exact supplied chemical identifier; do not invent a common compound name.'])
 elif record['dataset']=='sciqa':
  projected=' '.join(state.get('target_variables',[])).lower()
  if 'code' in projected:intent['kind']='research_reproducibility_resource'
  elif 'max' in projected or ('metric' in projected and re.search(r'\bMAX\s*\(',q,re.I)):intent['kind']='reported_benchmark_result_with_metric'
  elif 'model' in projected and state['features']['ranking']:intent['kind']='model_ranked_by_a_specific_metric'
  elif 'model' in projected:intent['kind']='models_evaluated_on_dataset'
  elif 'metric' in projected:intent['kind']='benchmark_evaluation_metrics'
  elif 'dataset' in projected:intent['kind']='scientific_benchmark_dataset'
  else:intent['kind']='research_entities_or_resources'
  intent['warnings']=['Model, dataset, task, metric and reported score are different scientific roles.','Identifier/label pairs represent one scientific object; avoid implementation-level column listings.']
  if state['features']['ranking']:intent['warnings'].append('State the actual query ranking and metric; highest numeric value is not automatically scientifically best, especially for losses or error measures.')
 elif record['dataset']=='primekgqa':
  intent.update(kind='biomedical_relation' if state['features']['relation_target'] else 'biomedical_entity',warnings=['A projected predicate asks for a relationship, not an organ/gene/disease entity.','Association/expression is not a clinical causal or therapeutic claim.'])
 elif record['dataset']=='geoquestions1089':
  intent.update(kind='spatial_scientific_query',warnings=['Preserve geometry predicate, direction, distance/unit and comparison population. Geometry variables need not be verbalized as implementation metadata.'])
 return intent
```

## 2. Router · 定向生成、读回与裁决 / Routed generation, readback and comparison

严格测试工作器将对齐路由分发到 `retrieval4`。`contrastive4` 的可选文字来自同一构造器。两路共享 `READ` 和 `JUDGE`。

`experiments/science_targeted_router_test_20261103/scripts/worker.py:9–19` · `batch`

```python
def batch(engine,rows,candidates,memory):
 groups={};result=[None]*len(rows)
 for i,r in enumerate(rows):groups.setdefault(candidates.route(r)[0],[]).append(i)
 for route,indices in groups.items():
  rs=[rows[i] for i in indices]
  if route=='aligned_target':
   xs=router.span.run_batch(engine,rs,'retrieval4',memory)
   for x in xs:x['route']=route;x['reused_validation_trajectory']=False
  else:xs=router.run_batch(engine,rs,candidates)
  for i,x in zip(indices,xs):result[i]=x
 return result
```

`experiments/science_targeted_20261103/scripts/method.py:31–31` · `GEN`

```python
GEN='''Generate one concise natural English question for the supplied scientific source and answer target. Return JSON {"question":"..."}. Keep the requested answer type and all necessary conditions, directed relations, units and comparison scope. The answer preview may be incomplete. Do not reveal the answer. The examples show language and structure only; never copy their entities. A relation target asks for the relation, not one of its endpoints. An association is not causation. Do not describe database execution or append generic phrases about the provided query. Do not add conditions absent from the source. Prefer a direct question with ordinary wording. Variable names and result-label columns are implementation details, not extra scientific targets.'''
```

`experiments/science_targeted_20261103/scripts/method.py:32–32` · `READ`

```python
READ='''Read only the literal question. Do not answer it and use no world knowledge. Return exactly JSON {"target_kind":"entity|property|relation|boolean|count|unknown","target_quote":"exact substring identifying what is asked","condition_quotes":["exact substring"],"entity_quotes":["exact substring"],"ambiguous":false}. Every nonempty quote must be copied character-for-character from the question. Do NOT infer names, countries, scientific relationships, units or values. An entity mentioned in a question is not its answer. Record only explicit conditions. If target cannot be read, use unknown and ambiguous true. For relation questions the target is the relationship, not its endpoint. Do not repair or complete the question.'''
```

`experiments/science_targeted_20261103/scripts/method.py:33–33` · `JUDGE`

```python
JUDGE='''Compare question A and question B against the supplied source. Prioritize correct scientific answer target, directed relationships, complete required conditions, faithful units and comparisons, and natural concise wording. The independent readback of B contains only question spans, not external facts. Do not treat a source documentation note as a question error. Do not require the question to disclose its answer. Do not invent a specific relation when that relation is the unknown answer. OPTIONAL labels are not extra requested scientific quantities. If both have the same valid meaning choose equal. Return JSON {"choice":"A|B|equal|unknown","B_valid":true|false,"uncertain":true|false,"reason":"brief concrete reason"}. Select B only if at least as faithful to the complete source. Do not prefer added background or database-execution wording.'''
```

`experiments/science_targeted_20261103/scripts/method.py:30–30` · `msg`

```python
def msg(system,data):return [dict(role='system',content=system),dict(role='user',content=js(data))]
```

`experiments/science_targeted_20261103/scripts/method.py:35–38` · `generation`

```python
def generation(r,arm,memory):
 examples=memory.choose(r);payload=dict(source=r['input'],scientific_goal=scientific_view(r),train_examples=[dict(source=x['input'],question=x['question']) for x in examples],answer_preview_is_not_necessarily_exhaustive=True)
 if arm=='contrastive4':payload['target_and_constraint_checklist']={k:RULES[k] for k in r['science_state']['active_rules'] if k!='memory_is_not_evidence'};payload['instruction']='First determine which variable is the scientific answer and which facts only constrain it. Mentally contrast a relation question with an entity question and conjunction with alternatives. Output only the shortest faithful question. Do not expose this reasoning.'
 return msg(GEN,payload),[x['id'] for x in examples]
```

`experiments/science_targeted_20261103/scripts/method.py:58–70` · `run_batch`

```python
def run_batch(engine,rows,arm,memory):
 prompts=[];ids=[]
 for r in rows:
  m,ex=generation(r,arm,memory);prompts.append(m);ids.append(ex)
 raw,t1=engine.call(prompts,max_new=256);qs=[question(x) for x in raw]
 raw,t2=engine.call([msg(READ,dict(question=q)) for q in qs],max_new=320);ps=[parse(x) for x in raw]
 raw,t3=engine.call([msg(JUDGE,dict(source=r['input'],scientific_goal=scientific_view(r),A=r['incumbent'],B=q,B_readback=p if valid_readback(q,p) else None)) for r,q,p in zip(rows,qs,ps)],max_new=256);judges=[parse(x) for x in raw]
 out=[]
 for r,q,p,j,ex,a,b,c in zip(rows,qs,ps,judges,ids,t1,t2,t3):
  safe=semantic_guard(r,q,p);equal_shorter=j.get('choice')=='equal' and len(q.split())<len(r['incumbent'].split())
  accept=safe and j.get('B_valid') is True and j.get('uncertain') is False and (j.get('choice')=='B' or equal_shorter)
  out.append(dict(id=r['id'],dataset=r['dataset'],split=r['split'],arm=arm,incumbent=r['incumbent'],candidate=q,question=q if accept else r['incumbent'],accepted=accept,readback=p,readback_valid=valid_readback(q,p),semantic_guard=safe,judge=j,memory_ids=ex,calls=3,prefix_calls=r['prefix_calls'],trace=[a,b,c]))
 return out
```

`experiments/science_targeted_router_20261103/scripts/method.py:28–49` · `run_batch`

```python
def run_batch(engine,rows,candidates):
 out=[];pending=[];prompts=[]
 for r in rows:
  route,p=candidates.route(r)
  x=dict(id=r['id'],dataset=r['dataset'],split=r['split'],route=route,incumbent=r['incumbent'],candidate=r['incumbent'],question=r['incumbent'],accepted=False,calls=0,prefix_calls=r['prefix_calls'],trace=[])
  if route=='aligned_target':
   cached=candidates.replay[r['id']];assert cached['incumbent']==r['incumbent'] and cached['split']==r['split']=='validation'
   x.update(candidate=cached['candidate'],question=cached['question'],accepted=cached['accepted'],calls=cached['calls'],trace=cached['trace'],reused_validation_trajectory=True,readback=cached['readback'],judge=cached['judge'])
  elif route=='qualified_program':
   x.update(candidate=p['question'],program=p);pending.append((len(out),r));prompts.append(span.msg(span.READ,dict(question=p['question'])))
  out.append(x)
 if pending:
  raws,traces=engine.call(prompts,max_new=320);ps=[parse(raw) for raw in raws]
  review=[]
  for (i,r),p,t in zip(pending,ps,traces):
   x=out[i];x['readback']=p;x['trace'].append(t)
   review.append(span.msg(span.JUDGE,dict(source=r['input'],scientific_goal=span.scientific_view(r),A=r['incumbent'],B=x['candidate'],B_readback=p if span.valid_readback(x['candidate'],p) else None)))
  raws,traces=engine.call(review,max_new=256)
  for (i,r),raw,t in zip(pending,raws,traces):
   x=out[i];j=parse(raw);safe=span.semantic_guard(r,x['candidate'],x['readback']);accept=safe and j.get('B_valid') is True and j.get('uncertain') is False and j.get('choice') in ['B','equal']
   x.update(judge=j,semantic_guard=safe,accepted=accept,question=x['candidate'] if accept else x['incumbent'],calls=2);x['trace'].append(t)
 return out
```

## 3. External · 目标生成与盲源读回 / Goal generation and source-blind readback

严格流水线调用 `generate_batch`。独立校准工作器复用同一个 `reader`，下列两个 `calibration` 函数给出其两组完整问句构造。

`experiments/science_external_target_interface_20261103/scripts/method.py:9–9` · `GEN`

```python
GEN='''Generate one concise English scientific question asking exactly the supplied goal using only the complete source. Return JSON {"question":"..."}. Use [[E0]] once to denote the source entity; a tool restores its exact identifier. For chemical properties ask for the property, not a list of database columns, provenance, units or optional reference-state metadata. For ontology annotations ask for the named annotation without disclosing its answer. Do not infer biological nonexistence from absent annotations. Do not add experimental conditions. Preserve explicit boolean polarity. The goal is a source-supported question, not a claim to recover a unique original author intent.'''
```

`experiments/science_external_target_interface_20261103/scripts/method.py:8–8` · `READ`

```python
READ='''Interpret only the literal question without answering it or seeing its source. Return exactly JSON {"kind":"value|unit|boolean|unknown","field":"one field_dictionary key or unknown","subjects":["E0"],"negated":false,"qualifiers":[]}. Use value for both chemical property values and ontology annotation values. Use unit only when the question asks for a measurement unit, and boolean for whether a flag holds. subjects contains unbracketed IDs E0 or E1, copied from explicitly mentioned placeholders. negated is true only for explicit question negation such as not or isn't; otherwise false. qualifiers lists exact question spans stating extra conditions, such as temperature or comparisons. Do not put a question's absent conditions or ordinary entity name into qualifiers. For vague intent use kind unknown. No field, subject or condition may be inferred from an unseen goal or query.'''
```

`experiments/science_external_target_interface_20261103/scripts/method.py:10–10` · `msg`

```python
def msg(system,payload):return [dict(role='system',content=system),dict(role='user',content=js(payload))]
```

`experiments/science_external_target_interface_20261103/scripts/method.py:11–17` · `dictionary`

```python
def dictionary(rows):
 fields=dict(OBO_FIELDS,is_obsolete='obsolete')
 for r in rows:
  g=compile_goal(r)
  if g:fields[g['field']]=g['label']
 for f in ['MeltingPoint','BoilingPoint','MolecularWeight','LogP']:fields.setdefault(f,re.sub(r'([a-z])([A-Z])',r'\1 \2',f))
 return fields
```

`experiments/science_external_target_interface_20261103/scripts/method.py:19–19` · `reader`

```python
def reader(q,fields):return msg(READ,dict(question=q,field_dictionary=fields,entity_dictionary={'E0':'[[E0]]','E1':'[[E1]]'}))
```

`experiments/science_external_target_interface_20261103/scripts/method.py:98–111` · `generate_batch`

```python
def generate_batch(engine,rows,fields):
 goals=[compile_goal(r) for r in rows];prompts=[]
 for r,g in zip(rows,goals):
  assert g
  masked_goal={k:g[k] for k in ['kind','field','label','qualifiers','intent']};masked_goal['subject']='[[E0]]'
  prompts.append(msg(GEN,dict(source=entity_mask(r['input'],g),goal=masked_goal)))
 raws,t1=engine.call(prompts,max_new=192);questions=[question(x) for x in raws]
 raws,t2=engine.call([reader(q,fields) for q in questions],max_new=192);out=[]
 for r,g,q,raw,a,b in zip(rows,goals,questions,raws,t1,t2):
  p=parse(raw);check=verify(q,p,g,fields);candidate=restore(q,g);answer=flat_answer(r['input']);leak=bool(candidate and g['kind']=='annotation' and answer and re.search(r'(?<!\w)'+re.escape(answer)+r'(?!\w)',candidate,re.I))
  accept=check['accepted'] and bool(candidate) and not leak and q.endswith('?') and q.count('?')==1
  check['literal_answer_disclosure']=leak
  out.append(dict(id=r['id'],dataset=r['dataset'],split=r['split'],incumbent=r['incumbent'],candidate=candidate,question=candidate if accept else r['incumbent'],accepted=accept,goal=g,masked_question=q,program=p,verification=check,calls=2,prefix_calls=r['prefix_calls'],trace=[a,b]))
 return out
```

`experiments/science_external_target_interface_20261103/scripts/targets.py:4–4` · `OBO_FIELDS`

```python
OBO_FIELDS={'namespace':'namespace','alt_id':'alternative identifier','replaced_by':'replacement term','name':'name','id':'identifier'}
```

`experiments/science_external_target_interface_20261103/scripts/targets.py:13–45` · `compile_goal`

```python
def compile_goal(r):
 src=r['input'];q=src['query'];e=src['qg_evidence']
 if q:
  if not re.search(r'\bos:Species\b',q) or re.search(r'\b(FILTER|COUNT|GROUP|ORDER|LIMIT|UNION|MINUS|BIND)\b',q,re.I):return None
  props=list(dict.fromkeys(x for x in re.findall(r'os:has([A-Z][A-Za-z0-9]*)',q) if x not in ['Identifier','Provenance','ReferenceState']))
  if len(props)!=1:return None
  try:bindings=json.loads(e.removeprefix('Published query bindings: '))
  except (ValueError,TypeError):return None
  subject=bindings.get('species')
  if not isinstance(subject,str) or subject not in q:return None
  if len(bindings)!=1:return None
  field=props[0];label=re.sub(r'([a-z])([A-Z])',r'\1 \2',field)
  return dict(kind='property',field=field,label=label,subject=subject,subject_id='E0',qualifiers=[],source_kind='chemical_observation',intent='source_query_projection',quote='os:has'+field)
 if '[Term]' not in e:return None
 a=flat_answer(src)
 if a is None:return None
 fields={}
 for line in e.splitlines():
  m=re.match(r'^([a-z][a-z0-9_]*):\s*(.*)',line)
  if m:fields.setdefault(m.group(1),[]).append(m.group(2))
 if len(fields.get('id',[]))!=1 or len(fields.get('name',[]))!=1:return None
 if a.lower() in ['true','false']:
  # An explicit field is required; absence of is_obsolete is not treated as false.
  if fields.get('is_obsolete')!=[a.lower()]:return None
  field='is_obsolete';kind='boolean';label='obsolete'
 else:
  hits=[]
  for key in OBO_FIELDS:
   if a in fields.get(key,[]):hits.append(key)
  if len(hits)!=1:return None
  field=hits[0];kind='annotation';label=OBO_FIELDS[field]
 subject=fields['name'][0] if field=='id' else fields['id'][0]
 return dict(kind=kind,field=field,label=label,subject=subject,subject_id='E0',qualifiers=[],source_kind='ontology_record',intent='one_source_supported_goal_not_unique_author_intent',quote=field+': '+fields[field][0])
```

`experiments/science_external_target_interface_20261103/scripts/targets.py:47–54` · `entity_mask`

```python
def entity_mask(source,goal):
 # Reversible exact substitution, never clipping or shortening source evidence.
 def change(x):
  if isinstance(x,str):return x.replace(goal['subject'],'[[E0]]')
  if isinstance(x,list):return [change(v) for v in x]
  if isinstance(x,dict):return {k:change(v) for k,v in x.items()}
  return x
 return change(source)
```

`experiments/science_external_target_interface_20261103/scripts/targets.py:60–66` · `render`

```python
def render(goal):
 # Used to build synthetic controls, not assumed to match any evaluation reference.
 if goal['kind']=='boolean':return 'Is [[E0]] obsolete?'
 if goal['field']=='replaced_by':return 'Which term replaces [[E0]]?'
 if goal['field']=='namespace':return 'Which namespace does [[E0]] belong to?'
 if goal['field']=='alt_id':return 'What is the alternative identifier of [[E0]]?'
 return 'What is the '+goal['label']+' of [[E0]]?'
```

`experiments/science_external_target_interface_20261103/scripts/method.py:75–96` · `calibration`

```python
def calibration(fields):
 cases=[]
 for field in ['MeltingPoint','BoilingPoint','MolecularWeight','LogP','namespace','alt_id','replaced_by','name','id','is_obsolete']:
  kind='property' if field[0].isupper() else 'boolean' if field=='is_obsolete' else 'annotation'
  g=dict(field=field,label=fields[field],kind=kind,subject='hypothetical entity',subject_id='E0',qualifiers=[])
  if field=='namespace':q='Which namespace is [[E0]] assigned to?'
  elif field=='alt_id':q='Which alternative identifier is recorded for [[E0]]?'
  elif field=='replaced_by':q='Which replacement term is recorded for [[E0]]?'
  elif field=='is_obsolete':q='Is [[E0]] marked as obsolete?'
  else:q='For [[E0]], what is the '+g['label']+'?'
  cases.append(dict(id=field+'/valid',goal=g,question=q,expected=True))
  cases.append(dict(id=field+'/other_subject',goal=g,question=q.replace('[[E0]]','[[E1]]'),expected=False))
  cases.append(dict(id=field+'/extra_subject',goal=g,question=q.replace('[[E0]]','[[E0]] and [[E1]]'),expected=False))
  if kind=='annotation':
   other_field='alt_id' if field=='id' else 'id';other_goal=dict(g,field=other_field,label=fields[other_field]);cases.append(dict(id=field+'/wrong_annotation',goal=g,question=render(other_goal),expected=False))
  cases.append(dict(id=field+'/condition',goal=g,question=q[:-1]+' at a temperature of 310 K?',expected=False))
  cases.append(dict(id=field+'/ambiguous',goal=g,question='What can you tell me about [[E0]]?',expected=False))
  other=dict(g,field='BoilingPoint' if field!='BoilingPoint' else 'MeltingPoint',label=fields['BoilingPoint' if field!='BoilingPoint' else 'MeltingPoint'],kind='property')
  cases.append(dict(id=field+'/wrong_target',goal=g,question=render(other),expected=False))
  if kind=='property':cases.append(dict(id=field+'/unit',goal=g,question='What unit is used for the '+fields[field]+' of [[E0]]?',expected=False))
  if kind=='boolean':cases.append(dict(id=field+'/negation',goal=g,question='Is [[E0]] not obsolete?',expected=False))
 return cases
```

`experiments/science_external_targets_20261103/scripts/method.py:66–83` · `calibration`

```python
def calibration(fields):
 cases=[]
 for field in ['MeltingPoint','BoilingPoint','MolecularWeight','LogP','namespace','alt_id','replaced_by','name','id','is_obsolete']:
  kind='property' if field[0].isupper() else 'boolean' if field=='is_obsolete' else 'annotation'
  g=dict(field=field,label=fields[field],kind=kind,subject='hypothetical entity',subject_id='E0',qualifiers=[])
  q=render(g)
  cases.append(dict(id=field+'/valid',goal=g,question=q,expected=True))
  cases.append(dict(id=field+'/other_subject',goal=g,question=q.replace('[[E0]]','[[E1]]'),expected=False))
  cases.append(dict(id=field+'/extra_subject',goal=g,question=q.replace('[[E0]]','[[E0]] and [[E1]]'),expected=False))
  if kind=='annotation':
   other_field='alt_id' if field=='id' else 'id';other_goal=dict(g,field=other_field,label=fields[other_field]);cases.append(dict(id=field+'/wrong_annotation',goal=g,question=render(other_goal),expected=False))
  cases.append(dict(id=field+'/condition',goal=g,question=q[:-1]+' at 300 K?',expected=False))
  cases.append(dict(id=field+'/ambiguous',goal=g,question='What about [[E0]]?',expected=False))
  other=dict(g,field='BoilingPoint' if field!='BoilingPoint' else 'MeltingPoint',label=fields['BoilingPoint' if field!='BoilingPoint' else 'MeltingPoint'],kind='property')
  cases.append(dict(id=field+'/wrong_target',goal=g,question=render(other),expected=False))
  if kind=='property':cases.append(dict(id=field+'/unit',goal=g,question='What unit is used for the '+fields[field]+' of [[E0]]?',expected=False))
  if kind=='boolean':cases.append(dict(id=field+'/negation',goal=g,question='Is [[E0]] not obsolete?',expected=False))
 return cases
```

## 4. Prime · 源视图生成 / Source-view generation

严格工作器传入 `view` 臂，并使用 `grammar.parse_question` 与 `program.verify` 程序裁决。共享方法也定义了模型读回 `READ` 和比较 `JUDGE`，供同文件的实验分支调用，以下保留该分支的完整提示模板以及实际工作器的调用顺序。

`experiments/science_prime_grammar_test_20261103/scripts/method.py:18–18` · `GEN`

```python
GEN='''Generate one concise natural English question for the supplied scientific source and answer target. Return JSON {"question":"..."}. Keep the requested answer type and all necessary conditions, directed relations, units and comparison scope. The answer preview may be incomplete. Do not reveal the answer. The examples show language and structure only; never copy their entities. A relation target asks for the relation, not one of its endpoints. An association is not causation. Do not describe database execution or append generic phrases about the provided query. Do not add conditions absent from the source. Prefer a direct question with ordinary wording. Variable names and result-label columns are implementation details, not extra scientific targets.'''
```

`experiments/science_prime_grammar_test_20261103/scripts/method.py:17–17` · `msg`

```python
def msg(system,data):return [dict(role='system',content=system),dict(role='user',content=js(data))]
```

`experiments/science_prime_grammar_test_20261103/scripts/method.py:22–24` · `current_source`

```python
def current_source(r,arm):
 from source_view import compile_view
 return compile_view(r)['source'] if arm=='view' else r['input']
```

`experiments/science_prime_grammar_test_20261103/scripts/method.py:26–29` · `generation`

```python
def generation(r,arm,memory):
 examples=memory.choose(r);payload=dict(source=current_source(r,arm),scientific_goal=scientific_view(r),train_examples=[dict(source=x['input'],question=x['question']) for x in examples],answer_preview_is_not_necessarily_exhaustive=True)
 if arm=='contrastive4':payload['target_and_constraint_checklist']={k:RULES[k] for k in r['science_state']['active_rules'] if k!='memory_is_not_evidence'};payload['instruction']='First determine which variable is the scientific answer and which facts only constrain it. Mentally contrast a relation question with an entity question and conjunction with alternatives. Output only the shortest faithful question. Do not expose this reasoning.'
 return msg(GEN,payload),[x['id'] for x in examples]
```

`experiments/science_prime_grammar_test_20261103/scripts/source_view.py:8–27` · `compile_view`

```python
def compile_view(row):
 if row['dataset']!='primekgqa' or row['science_state']['parse_status']!='parsed':return None
 q=row['input']['query']
 if re.search(r'\b(OPTIONAL|UNION|MINUS|FILTER|BIND|SERVICE|VALUES|GROUP|ORDER|LIMIT|OFFSET|COUNT|ASK)\b',q,re.I):return None
 # Only the released SELECT DISTINCT simple conjunction format is admitted.
 if not re.fullmatch(r'\s*SELECT\s+(?:DISTINCT\s+)?(?:\?\w+\s*)+WHERE\s*\{+.*\}+\s*',q,re.I|re.S):return None
 triples=TRIPLE.findall(q);facts=[x.split(' — ') for x in row['input']['qg_evidence'].splitlines() if x.strip()]
 if not triples or len(triples)!=len(facts) or any(len(x)!=3 for x in facts):return None
 body=q[q.index('{'):];residual=TRIPLE.sub('',body)
 if re.sub(r'[\s{}.]+','',residual):return None
 mapping=collections.defaultdict(set)
 for triple,labels in zip(triples,facts):
  for token,label in zip(triple,labels):mapping[token].add(label.strip())
 if any(len(labels)!=1 for labels in mapping.values()):return None
 targets=row['science_state']['target_variables']
 if not targets or any(t not in mapping for t in targets):return None
 cleanfacts=[' — '.join(token if token.startswith('?') else label.strip() for token,label in zip(triple,labels)) for triple,labels in zip(triples,facts)]
 constants=sorted({next(iter(mapping[token])) for triple in triples for token in [triple[0],triple[2]] if not token.startswith('?')})
 answers=sorted({next(iter(mapping[t])) for t in targets if all(triple[1]!=t for triple in triples)})
 return dict(source=dict(query=q,qg_evidence='\n'.join(cleanfacts),answer_preview='',options=[]),targets=targets,triples=triples,required_node_labels=constants,answer_only_labels=[x for x in answers if x.casefold() not in {c.casefold() for c in constants}],qualification='Released triple/fact order alignment with consistent labels. All original query text and triple constraints retained; answer bindings omitted from the language-model source view. Not KG execution.')
```

`experiments/science_prime_grammar_test_20261103/scripts/worker.py:11–24` · `run_batch`

```python
def run_batch(engine,rows,memory):
 result=[dict(id=r['id'],dataset=r['dataset'],split=r['split'],incumbent=r['incumbent'],candidate=r['incumbent'],question=r['incumbent'],accepted=False,calls=0,prefix_calls=r['prefix_calls'],trace=[],route='unsupported_source_unchanged') for r in rows];active=[];goals={}
 for i,r in enumerate(rows):
  g=compile_goal(r)
  if g is not None:active.append(i);goals[i]=g
 if not active:return result
 prompts=[];ids=[]
 for i in active:
  m,ex=generation(rows[i],'view',memory);prompts.append(m);ids.append(ex)
 raw,traces=engine.call(prompts,max_new=256)
 for i,s,t,ex in zip(active,raw,traces,ids):
  q=question(s);g=goals[i];names=sorted({x for tr in g['triples'] for x in [tr[0],tr[2]] if not x.startswith('?')});p=parse_question(q,names);accepted=verify(q,p,g)
  result[i].update(candidate=q,question=q if accepted else rows[i]['incumbent'],accepted=accepted,calls=1,trace=[t],memory_ids=ex,source_goal=g,interpretation=p,route='whole_question_graph_match' if accepted else 'candidate_rejected')
 return result
```

`experiments/science_prime_grammar_test_20261103/scripts/method.py:19–19` · `READ`

```python
READ='''Read only the literal question. Do not answer it and use no world knowledge. Return exactly JSON {"target_kind":"entity|property|relation|boolean|count|unknown","target_quote":"exact substring identifying what is asked","condition_quotes":["exact substring"],"entity_quotes":["exact substring"],"ambiguous":false}. Every nonempty quote must be copied character-for-character from the question. Do NOT infer names, countries, scientific relationships, units or values. An entity mentioned in a question is not its answer. Record only explicit conditions. If target cannot be read, use unknown and ambiguous true. For relation questions the target is the relationship, not its endpoint. Do not repair or complete the question.'''
```

`experiments/science_prime_grammar_test_20261103/scripts/method.py:20–20` · `JUDGE`

```python
JUDGE='''Compare question A and question B against the supplied source. Prioritize correct scientific answer target, directed relationships, complete required conditions, faithful units and comparisons, and natural concise wording. The independent readback of B contains only question spans, not external facts. Do not treat a source documentation note as a question error. Do not require the question to disclose its answer. Do not invent a specific relation when that relation is the unknown answer. OPTIONAL labels are not extra requested scientific quantities. If both have the same valid meaning choose equal. Return JSON {"choice":"A|B|equal|unknown","B_valid":true|false,"uncertain":true|false,"reason":"brief concrete reason"}. Select B only if at least as faithful to the complete source. Do not prefer added background or database-execution wording.'''
```

`experiments/science_prime_grammar_test_20261103/scripts/method.py:52–64` · `active_batch`

```python
def active_batch(engine,rows,arm,memory):
 prompts=[];ids=[]
 for r in rows:
  m,ex=generation(r,arm,memory);prompts.append(m);ids.append(ex)
 raw,t1=engine.call(prompts,max_new=256);qs=[question(x) for x in raw]
 raw,t2=engine.call([msg(READ,dict(question=q)) for q in qs],max_new=320);ps=[parse(x) for x in raw]
 raw,t3=engine.call([msg(JUDGE,dict(source=current_source(r,arm),scientific_goal=scientific_view(r),A=r['incumbent'],B=q,B_readback=p if valid_readback(q,p) else None)) for r,q,p in zip(rows,qs,ps)],max_new=256);judges=[parse(x) for x in raw]
 out=[]
 for r,q,p,j,ex,a,b,c in zip(rows,qs,ps,judges,ids,t1,t2,t3):
  safe=semantic_guard(r,q,p);equal_shorter=j.get('choice')=='equal' and len(q.split())<len(r['incumbent'].split())
  accept=safe and j.get('B_valid') is True and j.get('uncertain') is False and (j.get('choice')=='B' or equal_shorter)
  out.append(dict(id=r['id'],dataset=r['dataset'],split=r['split'],arm=arm,incumbent=r['incumbent'],candidate=q,question=q if accept else r['incumbent'],accepted=accept,readback=p,readback_valid=valid_readback(q,p),semantic_guard=safe,judge=j,memory_ids=ex,calls=3,prefix_calls=r['prefix_calls'],trace=[a,b,c]))
 return out
```

## 5. Post · 确定性处理 / Deterministic postprocessing

本阶段的实际入口为 `stage.postprocess`。该函数执行空间表述、地理策略和 GoKG 名称及路径处理。

`experiments/science_ablation_strict_20261105/scripts/stage.py:117–140` · `postprocess`

```python
def postprocess(rows,cfg,bank,dest):
 # Stage-isolated imports avoid the spatial/Prime program module name collision.
 sys.path.insert(0,str(EXP/'science_spatial_train_wording_20261103/scripts'))
 spatial=module('spatial_wording',EXP/'science_spatial_train_wording_20261103/scripts/evaluate.py')
 sys.modules.pop('program',None)
 sys.path.insert(0,str(EXP/'science_spatial_direction_wording_20261103/scripts'))
 direction=module('direction_wording',EXP/'science_spatial_direction_wording_20261103/scripts/evaluate.py')
 border=json.loads((EXP/'science_spatial_train_wording_20261103/reports/train_policy.json').read_text()) if cfg['memory'] else dict(enabled=False);cardinal=json.loads((EXP/'science_spatial_direction_wording_20261103/reports/train_audit.json').read_text()) if cfg['memory'] else dict(enabled=False)
 if not cfg['memory'] or cfg['pool_size']<606 or cfg.get('holdout'):border=dict(border,enabled=False);cardinal=dict(cardinal,enabled=False)
 alias=module('go_alias',EXP/'science_entity_surface_20261103/scripts/evaluate.py');path=module('go_paths',EXP/'science_go_intermediate_target_20261103/scripts/paths.py');declared=module('go_declared',EXP/'science_go_declared_names_20261103/scripts/evaluate.py')
 for r in rows:
  q=r['question'];ext=next((h for h in r['history'] if h['stage']=='external'),None);reason='unchanged'
  if r['dataset']=='geoquestions1089':
   s=dict(r,incumbent=q);q=spatial.surface.rewrite(s)
   if cfg['memory']:
    s['incumbent']=q;q=spatial.rewrite(s,border);s['incumbent']=q;q=direction.rewrite(s,cardinal)
  if r['dataset']=='scicueval_gokg':
   g=path.compile_goal(r)
   if ext:
    er=dict(ext,split=r['split'],id=r['id'],dataset=r['dataset']);q,_=alias.surface(er,r['input'])
   if g is not None:q=path.render(g);assert path.verify(q,g)
   if ext:q,reason,_=declared.realize(dict(ext),r['input'],q)
  r['question']=q;r['post_reason']=reason
 write(dest,rows)
```

## 训练期模板编译 / Train-time template compilation

冻结程序库记录了 14 次训练期编译调用。`synthesize_programs.run` 包含完整编译指令、用户载荷、两折选择和准入判据。此调用发生于经验构建期。

`experiments/science_agent_20261031_v6/scripts/synthesize_programs.py:15–67` · `run`

```python
def run(engine):
 rows=load(ROOT/'data/memory.jsonl');groups=collections.defaultdict(list)
 for r in rows:
  s=experience_schema(r)
  if not s:continue
  t=portable_template(r,s,r['question'])
  if not t or lexical_issues(r,r['question']):continue
  groups[s['key']].append(dict(id=r['id'],group=r['group'],dataset=r['dataset'],fold=int(digest(('program_crossfit',r['group']))[:8],16)%2,template=t['text'],bindings=s['bindings'],question=r['question'],record=r,canonical=s['canonical'],required_slots=sorted(s['bindings']) if s.get('require_all_slots') else []))
 eligible={k:xs for k,xs in groups.items() if len({x['group'] for x in xs})>=6 and all(sum(x['fold']==fold for x in xs)>=2 for fold in [0,1])}
 # Fixed finite budget; not selected using validation or test performance.
 keys=sorted(eligible,key=lambda k:(-len(eligible[k]),k))[:32];jobs=[]
 for key in keys:
  xs=eligible[key]
  for fold in [0,1]:
   fit=[x for x in xs if x['fold']!=fold]
   examples=collections.Counter(x['template'] for x in fit)
   state=xs[0]['record']['science_state']
   payload=dict(scientific_query_schema=xs[0]['canonical'],target_and_constraints={k:state[k] for k in ['query_type','target_variables','target_roles','operators','features','limits']},train_question_templates=[dict(template=t,count=n) for t,n in examples.most_common(10)],allowed_slots=sorted(xs[0]['bindings']),required_slots=xs[0]['required_slots'])
   ms=[dict(role='system',content='Compile three concise natural scientific question templates for the supplied query schema. Retain its answer target, comparison scope, scientific relations and conditions. Instance names must use exactly @@S0@@, @@S1@@ etc from allowed_slots. Do not introduce instance facts, answers, causal claims or new conditions. Human train templates may be noisy; source query semantics take precedence. Return JSON {"templates":["...","...","..."]} only.'),dict(role='user',content=js(payload))]
   jobs.append(dict(key=key,fold=fold,messages=ms))
 generated=collections.defaultdict(list);trace=[]
 for start in range(0,len(jobs),8):
  batch=jobs[start:start+8];raws,usage=engine.call([x['messages'] for x in batch],max_new=320)
  for job,raw,call in zip(batch,raws,usage):
   values=parse(raw).get('templates',[]);valid=[]
   if isinstance(values,list):
    representative=eligible[job['key']][0];bindings=representative['bindings']
    for t in values[:3]:
     if isinstance(t,str) and 3<=len(t)<=700 and '@@' in t and not any(s not in bindings for s in re.findall(r'@@(S\d+)@@',t)) and set(representative['required_slots'])<=set(re.findall(r'@@(S\d+)@@',t)):
      q=render(t,bindings)
      if q and not lexical_issues(representative['record'],q):valid.append(t)
   generated[(job['key'],job['fold'])]=valid;trace.append(dict(key=job['key'],heldout_fold=job['fold'],fit_ids=[x['id'] for x in eligible[job['key']] if x['fold']!=job['fold']],valid_templates=valid,trace=call))
  write(ROOT/'runs/program_synthesis_calls.jsonl',trace);print('PROGRAM_SYNTHESIS',min(start+8,len(jobs)),len(jobs),flush=True)
 standard={x['id']:x['question'] for x in load(ROOT.parent/'roleagent_baselines_20261029/runs/generation/standard/questions.jsonl') if x['split']=='train'}
 entries={};summary=[]
 for key in keys:
  xs=eligible[key];folds=[];all_candidates=set(x['template'] for x in xs);all_pairs=[];base_pairs=[]
  for fold in [0,1]:
   fit=[x for x in xs if x['fold']!=fold];held=[x for x in xs if x['fold']==fold]
   candidates=set(x['template'] for x in fit)|set(generated[(key,fold)]);all_candidates.update(candidates)
   chosen=max(candidates,key=lambda t:(utility(t,fit),t))
   pairs=[(render(chosen,x['bindings']) or '',[x['question']]) for x in held]
   baseline=[(standard[x['id']],[x['question']]) for x in held];a=metric.score_text(pairs);b=metric.score_text(baseline);all_pairs+=pairs;base_pairs+=baseline
   gain=(a['BLEU-4']+a['ROUGE-L']-b['BLEU-4']-b['ROUGE-L'])/2
   folds.append(dict(heldout_fold=fold,n=len(held),fit_n=len(fit),chosen=chosen,scores=a,baseline=b,gain=gain))
  a=metric.score_text(all_pairs);b=metric.score_text(base_pairs);gain=(a['BLEU-4']+a['ROUGE-L']-b['BLEU-4']-b['ROUGE-L'])/2
  chosen=max(all_candidates,key=lambda t:(utility(t,xs),t));enabled=gain>=.005 and a['ROUGE-L']>=.45 and min(x['gain'] for x in folds)>=-.01
  entry=dict(key=key,dataset=xs[0]['dataset'],template=chosen,support_groups=len({x['group'] for x in xs}),train_groups=sorted({x['group'] for x in xs}),train_ids=[x['id'] for x in xs],crossfit=folds,crossfit_exact=sum(normalized(q)==normalized(ref[0]) for q,ref in all_pairs)/len(xs),crossfit_gain_vs_standard=gain,crossfit_scores=a,enabled=enabled,evidence='Train-only meta-agent template compilation with two-way disjoint-source transfer and lexical scientific guards. A reference-similarity calibration, not a semantic correctness proof.')
  entries[key]=entry;summary.append({k:v for k,v in entry.items() if k not in ['train_ids','train_groups']})
 bank=dict(entries=entries,train_n=len(rows),validation_used=False,compiler_calls=len(jobs),compiler_output_tokens=sum(x['trace']['output_tokens'] for x in trace),compiler_input_tokens=sum(x['trace']['input_tokens'] for x in trace),source='train memory and original scientific query schemas only')
 save(ROOT/'data/program_memory.json',bank);save(ROOT/'reports/program_synthesis.json',dict(time=time.time(),enabled=sum(x['enabled'] for x in entries.values()),entries=summary,calls=len(jobs),train_groups_disjoint=True,validation_used=False,weight_updates=0))
 save(ROOT/'reports/program_synthesis_READY.json',dict(time=time.time(),sha256=digest((ROOT/'data/program_memory.json').read_text()),enabled=sum(x['enabled'] for x in entries.values())))
 print('PROGRAM_MEMORY_READY',len(entries),sum(x['enabled'] for x in entries.values()),flush=True)
```
