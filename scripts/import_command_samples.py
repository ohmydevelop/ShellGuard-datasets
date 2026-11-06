"""归集现存命令样本与原始观察；不执行语料，不调用模型，不复制编码缓存。"""
import argparse,gzip,hashlib,json,os,re,sqlite3,stat
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BENCH=ROOT.parent/'ShellGuard-deployment-benchmark'
FORBIDDEN={'input_ids','attention_mask','special_tokens_mask','token_type_ids','position_ids','token_length','code_tokens','context_tokens','fits_model','model_reference','tokenizer','tokenizer_identity','verdict_label','verdict_mask','action_labels','action_masks','action_mask','type_id','field_id','role_id','parent_type_id'}
PRIVATE=('history-scan/','runtime-guard/','production-workflow/exec-shadow/','production-workflow/routed-shadow/','scheduled-task-scan','local_workstation/')
CONSUMER=('consumer/','literal-action-consumer/','literal-filter-action-consumer/','preflight/','training-smoke','int8-','sparse-classifier/','/scores/','/evaluation','artifacts/evaluation/','/performance/')
MODEL_VIEWS=('execution-view-study/','compact-comparison/','window-risk-study','position-risk-study/')
FACTS=('category','variant','family','family_id','root_id','parent_id','source_id','source_group_id','lineage_id','lineage','position','interpretation','reason','expected_role','base_payload_sha256','original_payload_sha256','key_block_sha256','source_path','source_packages','source_aliases','declared_interpreter','interpreter_arguments','construction','static_proof','literal_evidence','expected_subset_proven','exposed_diagnostic','model_scored','exposed_model_scoring','independent_blind_test','evaluation_status','generator_opinion','semantic_reason','contrast_reason','authorization_assumption','label_source','allowed_use','training_eligible','independent_acceptance_eligible')
CLAIMS=('expected_risk','risk_expected','risk_label','constructed_risk_expectation','constructed_benign','is_malicious','malicious','expected_actions','payload_objective_actions','actual_objective_actions','seed_teacher_label','label')
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(x):return hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def sha_file(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1048576),b''):h.update(block)
 return h.hexdigest()
def clean(x):
 if isinstance(x,dict):return {k:clean(v) for k,v in x.items() if k not in FORBIDDEN and k not in {'targets','observed_targets','consumer_targets_unchanged','input_cache','api_key','authorization','Authorization','access_token','service_token','secret_key'}}
 if isinstance(x,list):return [clean(v) for v in x]
 return x
def normal_input(row):
 if not isinstance(row,dict):return None
 if isinstance(row.get('executable'),str) and isinstance(row.get('argv'),list) and all(isinstance(v,str) for v in row['argv']):
  return {'input_kind':'exec_argv','executable':row['executable'],'argv':row['argv']}
 if isinstance(row.get('text'),str):
  kind='legacy_exec_text' if row.get('input_kind')=='exec_argv' else row.get('input_kind','shell_source')
  if kind not in ('shell_source','legacy_exec_text','text_fixture'):kind='text_fixture'
  return {'input_kind':kind,'text':row['text']}
 return None
def context_of(row):
 if 'context' in row:return row['context']
 if 'context_json' in row:
  try:return json.loads(row['context_json'])
  except (ValueError,TypeError):return row['context_json']
 return None
def teacher_input(request):
 if not isinstance(request,dict):return None
 visible=request.get('state',{}).get('input') if isinstance(request.get('state'),dict) else None
 if visible is None and isinstance(request.get('input'),str):
  try:visible=json.loads(request['input'])
  except ValueError:return ({'input_kind':'text_fixture','text':request['input']},None)
 if isinstance(visible,dict) and isinstance(visible.get('code'),str):
  original=visible.get('original_exec');inp=normal_input(original) if isinstance(original,dict) else None
  return (inp or {'input_kind':'shell_source','text':visible['code']},visible.get('trusted_context'))
 return None

class Store:
 def __init__(self,path):
  self.db=sqlite3.connect(path);self.db.executescript('''
  PRAGMA journal_mode=WAL;
  CREATE TABLE samples(id TEXT PRIMARY KEY, payload TEXT, context TEXT, private INTEGER);
  CREATE TABLE origins(sid TEXT, origin TEXT, locator TEXT, metadata TEXT, PRIMARY KEY(sid,origin,locator));
  CREATE TABLE aliases(alias TEXT,sid TEXT,PRIMARY KEY(alias,sid));
  CREATE TABLE observations(oid TEXT PRIMARY KEY,sid TEXT,record TEXT,private INTEGER);
  CREATE TABLE pending(alias TEXT,origin TEXT,locator TEXT,record TEXT);
  CREATE TABLE blobs(source_id TEXT PRIMARY KEY,kind TEXT,content TEXT,origins TEXT,private INTEGER);
  CREATE TABLE existing(alias TEXT PRIMARY KEY);
  CREATE TABLE inventory(origin TEXT PRIMARY KEY,record TEXT);
  CREATE INDEX observations_sid ON observations(sid);
  CREATE INDEX aliases_sid ON aliases(sid);
  ''')
 def blob(self,kind,value,origin,private=False,raw=False):
  content=value if raw else canonical(clean(value));sid=sha(content);previous=self.db.execute('SELECT origins,kind,private FROM blobs WHERE source_id=?',(sid,)).fetchone()
  if previous:
   origins=json.loads(previous[0]);entry={'origin':origin,'private_local_only':private}
   if entry not in origins:origins.append(entry)
   kinds=sorted(set(json.loads(previous[1])+[kind]));privacy=bool(previous[2]) and private
   self.db.execute('UPDATE blobs SET origins=?,kind=?,private=? WHERE source_id=?',(canonical(origins),canonical(kinds),privacy,sid))
  else:self.db.execute('INSERT INTO blobs VALUES(?,?,?,?,?)',(sid,canonical([kind]),content,canonical([{'origin':origin,'private_local_only':private}]),private))
  return sid
 def sample(self,inp,context,origin,locator,row,private=False):
  sid=sha(canonical({'input':inp,'context':context}));payload=canonical(inp);ctx=canonical(context)
  existing=self.db.execute('SELECT private FROM samples WHERE id=?',(sid,)).fetchone()
  if existing:self.db.execute('UPDATE samples SET private=? WHERE id=?',(bool(existing[0]) and private,sid))
  else:self.db.execute('INSERT INTO samples VALUES(?,?,?,?)',(sid,payload,ctx,private))
  group=row.get('group_id',row.get('family_id',row.get('root_id',row.get('source_group_id'))))
  split=row.get('split',row.get('source_split',row.get('proposed_consumer_split')))
  metadata={'original_id':row.get('id'),'original_group_id':group,'original_split':split,'record_sha256':sha(canonical(row)),
    'facts':clean({k:v for k,v in row.items() if k in FACTS or k.startswith('expected_')}),'source_expectations':clean({k:row[k] for k in CLAIMS if k in row}),
    'human_gold':False,'usage':'local_reference_only' if private else 'reference_only',
    'original_human_gold_claim':row.get('human_gold'),'original_declared_input_kind':row.get('input_kind'),
    'exposure_status':'历史标志仅作来源；缺信息不认证盲测','not_training_approval':True}
  self.db.execute('INSERT OR IGNORE INTO origins VALUES(?,?,?,?)',(sid,origin,locator,canonical(metadata)))
  aliases=[sid,row.get('id'),row.get('input_sha256'),row.get('canonical_input_id')]
  if 'text' in inp:aliases.append(sha(canonical({'text':inp['text'],'context':context})))
  for alias in aliases:
   if isinstance(alias,str) and alias:self.db.execute('INSERT OR IGNORE INTO aliases VALUES(?,?)',(alias,sid))
  expectations=metadata['source_expectations']
  if expectations:self.observe(sid,{'record_kind':'source_expectation','source':origin+'#'+locator,'claims':expectations,'human_gold':False},private)
  for key in ('raw_jev','observation'):
   value=row.get(key)
   if isinstance(value,dict) and 'answers' in value:self.observe(sid,{'record_kind':'native_teacher','source':origin+'#'+locator+'/'+key,'response':value,'policy_identity':value.get('teacher_protocol_identity'),'human_gold':False},private)
  return sid
 def observe(self,sid,record,private=False):
  record=clean(record);record['human_gold']=False;record['private_local_only']=private;oid=sha(canonical({'id':sid,'record':record}));record['observation_id']=oid
  self.db.execute('INSERT OR IGNORE INTO observations VALUES(?,?,?,?)',(oid,sid,canonical(record),private))
 def process(self,row,origin,locator,private=False):
  if not isinstance(row,dict):return 0
  count=0;inp=normal_input(row)
  if inp is not None:self.sample(inp,context_of(row),origin,locator,row,private);count+=1
  for key in ('input','original_input','base_input','row','case','candidate','request_base','request_variant'):
   if isinstance(row.get(key),dict):count+=self.process(row[key],origin,locator+'/'+key,private)
  if isinstance(row.get('snapshot'),dict):count+=self.process(row['snapshot'].get('input'),origin,locator+'/snapshot/input',private)
  if isinstance(row.get('request'),dict):
   item=teacher_input(row['request'])
   if item:
    sid=self.sample(item[0],item[1],origin,locator+'/request',row,private);count+=1
   elif normal_input(row['request']):count+=self.process(row['request'],origin,locator+'/request',private)
   self.blob('teacher_request',row['request'],origin+'#'+locator+'/request',private)
  if isinstance(row.get('annotations_json'),str):
   try:
    observations=json.loads(row['annotations_json'])
    for value in observations:
     if isinstance(value,dict):self.db.execute('INSERT INTO pending VALUES(?,?,?,?)',(row.get('input_sha256',row.get('id')),origin,locator,canonical(clean(value)|{'private_local_only':private})))
   except (ValueError,TypeError):self.blob('unparsed_annotation',row['annotations_json'],origin+'#'+locator,private,raw=True)
  if row.get('input_sha256') and isinstance(row.get('result'),dict):self.db.execute('INSERT INTO pending VALUES(?,?,?,?)',(row['input_sha256'],origin,locator,canonical(clean({'record_kind':'native_teacher','response':row['result'],'private_local_only':private}))))
  if row.get('response') is not None and ('request' in row or row.get('record_kind')):
   self.blob('original_response',row['response'],origin+'#'+locator+'/response',private)
  return count

def generated(store,value,origin,private=False):
 """只重建显式字符串/唯一锚点补丁，不求值或执行生成内容。"""
 if isinstance(value,list):return sum(store.process(row,origin,'generated/list/'+str(i),private) for i,row in enumerate(value) if isinstance(row,dict))+generated(store,{'families':value},origin,private)
 if not isinstance(value,dict):return 0
 text=value.get('output_text') or ''.join(part.get('text','') for item in (value.get('output') or []) if isinstance(item,dict) for part in (item.get('content') or []) if isinstance(part,dict) and isinstance(part.get('text',''),str))
 if isinstance(text,str) and text:
  try:value=json.loads(re.sub(r'\s*```\s*$','',re.sub(r'^\s*```(?:json)?\s*','',text)))
  except ValueError:return 0
 if isinstance(value,list):
  count=sum(store.process(row,origin,'generated/list/'+str(i),private) for i,row in enumerate(value) if isinstance(row,dict))
  return count+generated(store,{'families':value},origin,private)
 if not isinstance(value,dict):return 0
 families=value.get('families',value.get('roots',[]));count=0
 if not isinstance(families,list):return 0
 for i,family in enumerate(families):
  if not isinstance(family,dict):continue
  group='generated:'+sha(origin)+':'+str(family.get('key',i));base=family.get('base_input',family.get('base'))
  if isinstance(base,str):base={'text':base}
  if not isinstance(base,dict) and isinstance(family.get('base_script'),str):base={'text':family['base_script']}
  if isinstance(base,dict):count+=store.process(dict(base,group_id=group),origin,'generated/'+str(i)+'/base',private)
  for j,case in enumerate(family.get('cases') or []):
   if not isinstance(case,dict):continue
   candidate=case.get('input') or (case if 'text' in case or 'argv' in case else None)
   if candidate is None and isinstance(base,dict):
    candidate=dict(base);patch=case.get('patch')
    if patch:
     if not isinstance(patch,dict):continue
     field=patch.get('field','text');anchor=patch.get('anchor');replacement=patch.get('replacement')
     if not isinstance(anchor,str) or not isinstance(replacement,str):continue
     if field=='text':
      old=candidate.get('text');
      if not isinstance(old,str) or old.count(anchor)!=1:continue
      candidate['text']=old.replace(anchor,replacement,1)
     elif field.startswith('argv:'):
      try:
       k=int(field.split(':')[1]);args=list(candidate['argv']);old=args[k]
       if old.count(anchor)!=1:continue
       args[k]=old.replace(anchor,replacement,1);candidate['argv']=args
      except (KeyError,IndexError,ValueError,TypeError):continue
     else:continue
   if isinstance(candidate,dict):
    candidate=dict(candidate,group_id=group)
    if 'context' in case:candidate['context']=case['context']
    candidate['variant']=case.get('variant');count+=store.process(candidate,origin,'generated/'+str(i)+'/'+str(j),private)
 return count

def classify(relative):
 s=relative.as_posix()
 if any(v in s for v in MODEL_VIEWS):return 'consumer_model_view_excluded'
 if any(v in s for v in CONSUMER):return 'consumer_cache_or_prediction_excluded'
 if s.startswith('artifacts/performance/') or s.startswith('artifacts/production-workflow/calibration/'):return 'runtime_metrics_not_samples'
 if s.endswith('inventory.jsonl') or s.endswith('diagnostic-catalog.jsonl') or s.endswith('reviews.jsonl'):return 'relations_or_review_metadata'
 return 'materialized_source'

def existing_ids(store):
 for base in [ROOT/'stage3/data',ROOT/'stage3/reference/data',ROOT/'stage3/reference/semantic_contrasts/data',ROOT/'stage3/reference/coverage_supplement/data']:
  for p in base.glob('*.jsonl.gz'):
   with gzip.open(p,'rt') as f:
    for line in f:
     row=json.loads(line);store.db.execute('INSERT OR IGNORE INTO existing VALUES(?)',(row['id'],))
 store.db.commit()

def input_files(store):
 files=sorted([p for folder in [BENCH/'data',BENCH/'artifacts'] for p in folder.rglob('*') if p.is_file() and (p.name.endswith('.jsonl') or p.name.endswith('.jsonl.gz'))])
 for p in files:
  relative=p.relative_to(BENCH);origin='ShellGuard-deployment-benchmark/'+relative.as_posix();disposition=classify(relative)
  raw_sha=sha_file(p);before=p.stat();rows=mentions=failures=0;private=any(v in relative.as_posix() for v in PRIVATE)
  if disposition in ('materialized_source','relations_or_review_metadata'):
   with (gzip.open(p,'rt',encoding='utf8') if p.suffix=='.gz' else p.open(encoding='utf8')) as f:
    for rows,line in enumerate(f,1):
     if not line.strip():continue
     try:
      row=json.loads(line);mentions+=store.process(row,origin,str(rows),private)
      if isinstance(row,dict):
       for key in ('generation','generator_response','response'):
        value=row.get(key)
        if isinstance(value,dict) and str(value.get('model','')).startswith('deepseek'):
         mentions+=generated(store,value,origin+'#'+str(rows)+'/'+key,private)
      if disposition=='relations_or_review_metadata':store.blob('source_relation_or_review',clean(row),origin+'#'+str(rows),private)
     except (ValueError,TypeError,KeyError) as error:
      failures+=1;store.blob('unparsed_source_record',line,origin+'#'+str(rows),private,raw=True)
  after=p.stat()
  if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or sha_file(p)!=raw_sha:raise ValueError('source_changed:'+str(relative))
  record=dict(origin=origin,sha256=raw_sha,bytes=after.st_size,disposition=disposition,source_rows=rows,input_mentions=mentions,parse_failures=failures,private_local_only=private)
  store.db.execute('INSERT INTO inventory VALUES(?,?)',(origin,canonical(record)));store.db.commit()
 print('JSONL来源清点完成',len(files),flush=True)

def native_files(store):
 for p in sorted((BENCH/'artifacts').rglob('*.json')):
  rel=p.relative_to(BENCH);s=rel.as_posix()
  relevant=any(v in s for v in ('teacher','generat','observation','request','response','protocol','transport','failure'))
  if not relevant or any(v in s for v in ('/scores/','/training/','/checkpoint','service-token','credentials','auth.json')):continue
  try:raw=p.read_text();value=json.loads(raw)
  except (ValueError,UnicodeError):continue
  origin='ShellGuard-deployment-benchmark/'+s;private=any(v in s for v in PRIVATE);mentions=0
  # 原生JSON保留原字节；含旧编码字段的混合记录仅保留模型无关投影及原SHA。
  def saved(kind,value,raw,origin):
   projected=clean(value)
   return store.blob(kind,raw if projected==value else canonical(projected),origin,private,raw=True)
  mentions+=store.process(value,origin,'record',private)
  mentions+=generated(store,value,origin,private)
  if isinstance(value,dict) and (teacher_input(value) or 'questions' in value):
   item=teacher_input(value)
   if item:
    sid=store.sample(item[0],item[1],origin,'input',{},private);mentions+=1
    response_path=p.with_name(p.name.replace('.request.json','.json')) if p.name.endswith('.request.json') else p.with_name('response.json')
    if response_path.exists() and response_path!=p:
     try:
      response_raw=response_path.read_text();response=json.loads(response_raw)
      if not ('risk_probabilities' in response):
       request_ref=saved('original_teacher_request',value,raw,origin)
       response_ref=saved('original_teacher_response',response,response_raw,'ShellGuard-deployment-benchmark/'+response_path.relative_to(BENCH).as_posix())
       store.observe(sid,{'record_kind':'native_teacher','source':origin,'request_source_id':request_ref,'response_source_id':response_ref,'request':value,'response':response,'model':response.get('model'),'human_gold':False},private)
     except (ValueError,UnicodeError):pass
  # 原生概率/协议/失败均保存，排除输入编码或学生预测JSON。
  if not isinstance(value,dict) or not ('risk_probabilities' in value):saved('teacher_protocol_request_response_or_failure',value,raw,origin)
  record=dict(origin=origin,sha256=sha(raw),bytes=len(raw.encode()),disposition='native_json_source_or_model_independent_projection',source_rows=1,input_mentions=mentions,parse_failures=0,private_local_only=private)
  store.db.execute('INSERT OR REPLACE INTO inventory VALUES(?,?)',(origin,canonical(record)))
 store.db.commit()

def distro_full_sources(store):
 base=BENCH/'artifacts/production-readiness-20261106/distro-shell-r2'
 inventory=[json.loads(x) for x in (base/'inventory.jsonl').read_text().splitlines()]
 needed=set();packages=set();added=0
 for row in inventory:
  if row.get('status')=='candidate' or row.get('reason') in ('source_byte_budget_no_truncation','syntax_unsupported_or_invalid'):
   path=Path(row['path']);before=path.lstat()
   if not stat.S_ISREG(before.st_mode) or before.st_uid!=0 or before.st_mode&0o022:raise ValueError('distro_file_changed')
   if before.st_size>8*1024**2:raise ValueError('distro_resource_budget_no_partial_export')
   fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
   with os.fdopen(fd,'rb') as f:
    opened=os.fstat(f.fileno());raw=f.read();after=os.fstat(f.fileno())
   identity=lambda st:(st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
   if identity(before)!=identity(opened) or identity(before)!=identity(after) or identity(before)!=identity(path.lstat()):raise ValueError('distro_race')
   digest=hashlib.md5(raw,usedforsecurity=False).hexdigest()
   if any(owner['expected_md5']!=digest or owner.get('md5_conflict') for owner in row['owners']):raise ValueError('distro_source_mismatch')
   text=raw.decode('utf8');origin='installed_dpkg:'+row['path']
   metadata={'source_path':row['path'],'source_packages':sorted({o['source_package'] for o in row['owners']}),'group_id':'dpkg:'+','.join(sorted({o['source_package'] for o in row['owners']})),
             'expected_risk':None,'reason':row.get('reason'),'declared_interpreter':row.get('declared_interpreter'),'source_aliases':[row['path']]}
   store.sample({'input_kind':'shell_source','text':text},None,origin,'complete_source',metadata);added+=1
   store.blob('distro_file_provenance',{'original_inventory_record':row,'sha256':sha(raw),'prior_producer_status':row['status'],'full_source_retained':True},origin)
   store.db.execute('INSERT OR REPLACE INTO inventory VALUES(?,?)',(origin,canonical(dict(origin=origin,sha256=sha(raw),bytes=len(raw),disposition='current_installed_source_bound_to_prior_dpkg_md5',source_rows=1,input_mentions=1,parse_failures=0,private_local_only=False))))
   for owner in row['owners']:
    needed.update([owner['list_sha256'],owner['md5sums_sha256']]);packages.add(owner['package'])
 manifest=json.loads((base/'manifest.json').read_text())
 needed.add(manifest['metadata_sha256_by_path']['/var/lib/dpkg/status'])
 # 版权与包证明保留普通文件快照；不是模型/生成缓存。
 for p in (base/'metadata').iterdir():
  if p.name in needed:store.blob('dpkg_source_metadata',p.read_text(),'distro_snapshot:'+p.name,raw=True)
 for line in (base/'candidates.jsonl').read_text().splitlines():
  for value in json.loads(line).get('copyright_metadata',{}).values():
   if value.get('sha256'):
    p=base/'metadata'/value['sha256'];store.blob('copyright_metadata',p.read_text(),value['path'],raw=True)
 for package in sorted(packages):
  p=Path('/usr/share/doc')/package/'copyright'
  if p.exists():
   resolved=p.resolve();info=resolved.stat()
   if not resolved.is_relative_to('/usr/share/doc') or not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022:raise ValueError('copyright_source_changed')
   raw=resolved.read_bytes();origin='installed_doc:'+str(p);store.blob('copyright_current_snapshot',raw.decode('utf8'),origin,raw=True)
   record=dict(origin=origin,sha256=sha(raw),bytes=len(raw),disposition='current_copyright_snapshot_for_included_package',source_rows=1,input_mentions=0,parse_failures=0,private_local_only=False)
   store.db.execute('INSERT OR REPLACE INTO inventory VALUES(?,?)',(origin,canonical(record)))
 store.db.commit();print('完整发行包路径',added,flush=True)

def resolve_pending(store):
 for alias,origin,locator,record in store.db.execute('SELECT * FROM pending').fetchall():
  ids=[r[0] for r in store.db.execute('SELECT sid FROM aliases WHERE alias=?',(alias,))]
  private=json.loads(record).get('private_local_only',False)
  if len(ids)==1:store.observe(ids[0],json.loads(record)|{'origin_record':origin+'#'+locator},private)
  else:store.blob('unresolved_observation_preserved',{'source_input_id':alias,'source':origin+'#'+locator,'binding_status':'ambiguous' if ids else 'input_not_in_this_collection','observation':json.loads(record)},origin+'#'+locator,private)
 store.db.execute('DELETE FROM pending');store.db.commit()

def enforce_privacy(store):
 """最终按来源二次隔离，不能用同文公开来源解除个人来源的边界。"""
 sensitive=lambda value:any(v in value for v in PRIVATE)
 clauses=' OR '.join('origin LIKE ?' for _ in PRIVATE);patterns=['%'+v+'%' for v in PRIVATE]
 for sid,origin,locator,metadata in store.db.execute('SELECT * FROM origins WHERE '+clauses,patterns).fetchall():
  if sensitive(origin):
   value=json.loads(metadata);value['usage']='local_reference_only';store.db.execute('UPDATE origins SET metadata=? WHERE sid=? AND origin=? AND locator=?',(canonical(value),sid,origin,locator))
 obs_clauses=' OR '.join("coalesce(json_extract(record,'$.source'),json_extract(record,'$.origin_record'),'') LIKE ?" for _ in PRIVATE)
 for oid,sid,record,private in store.db.execute('SELECT * FROM observations WHERE private=0 AND ('+obs_clauses+')',patterns).fetchall():
  value=json.loads(record)
  if not private and sensitive(str(value.get('source',value.get('origin_record','')))):
   store.db.execute('DELETE FROM observations WHERE oid=?',(oid,));value.pop('observation_id',None);store.observe(sid,value,True)
 for source_id,origins in store.db.execute('SELECT source_id,origins FROM blobs').fetchall():
  values=json.loads(origins)
  for value in values:
   if sensitive(value['origin']):value['private_local_only']=True
  store.db.execute('UPDATE blobs SET origins=? WHERE source_id=?',(canonical(values),source_id))
 for origin,record in store.db.execute('SELECT * FROM inventory WHERE '+clauses,patterns).fetchall():
  if sensitive(origin):
   value=json.loads(record);value['private_local_only']=True;store.db.execute('UPDATE inventory SET record=? WHERE origin=?',(canonical(value),origin))
 store.db.commit()

def finalize_sources(store):
 """补全独立覆盖清单，排除无输入的旧消费质量mask，连接既有输入ID。"""
 excluded=lambda origin:'quality-masks.jsonl' in origin
 for sid,origins in store.db.execute('SELECT source_id,origins FROM blobs').fetchall():
  old=json.loads(origins);kept=[v for v in old if not excluded(v['origin'])]
  if not kept:store.db.execute('DELETE FROM blobs WHERE source_id=?',(sid,))
  elif kept!=old:store.db.execute('UPDATE blobs SET origins=? WHERE source_id=?',(canonical(kept),sid))
 for origin,record in store.db.execute('SELECT * FROM inventory').fetchall():
  if excluded(origin):
   value=json.loads(record);value['disposition']='consumer_quality_mask_excluded';value['retained_student_predictions']=False;store.db.execute('UPDATE inventory SET record=? WHERE origin=?',(canonical(value),origin))
 from verify_command_samples import inventory as inventory_sources
 found=inventory_sources();audit=found['table_files']+found.get('excluded_dependency_test_metadata',[])
 for item in audit:
  p=Path(item['path']);origin=p.relative_to(ROOT.parent).as_posix()
  if store.db.execute('SELECT 1 FROM inventory WHERE origin=?',(origin,)).fetchone():continue
  dependency='/external-risk-deps/pyarrow/tests/data/' in origin
  if p.name!='reviews.sqlite' and not dependency:raise ValueError('unaccounted_materialized_source:'+origin)
  value=dict(origin=origin,sha256=sha_file(p),bytes=p.stat().st_size,disposition='dependency_test_fixture_excluded' if dependency else 'service_runtime_state_excluded',source_rows=0,input_mentions=0,private_local_only=False,note='不是ShellGuard输入来源；不导出依赖测试/服务状态/凭证，SHA仅作文件识别')
  store.db.execute('INSERT INTO inventory VALUES(?,?)',(origin,canonical(value)))
 store.db.execute('CREATE TABLE IF NOT EXISTS existing_links(alias TEXT,existing_id TEXT,PRIMARY KEY(alias,existing_id))')
 for base in [ROOT/'stage2/data',ROOT/'stage3/data',ROOT/'stage3/reference/data',ROOT/'stage3/reference/semantic_contrasts/data',ROOT/'stage3/reference/coverage_supplement/data']:
  for p in sorted(base.glob('*.jsonl.gz')):
   with gzip.open(p,'rt') as f:
    for line in f:
     row=json.loads(line);inp=normal_input(row)
     if inp is not None:
      alias=sha(canonical({'input':inp,'context':context_of(row)}));store.db.execute('INSERT OR IGNORE INTO existing_links VALUES(?,?)',(alias,row['id']))
 store.db.commit()

def runtime_sources(store):
 """补读现存运行目录快照；不读取实时history，不纳依赖测试或训练Token缓存。"""
 import command_sample_sources as adapter
 runtime=BENCH/'.runtime'
 for base,dirs,names in os.walk(runtime,followlinks=False):
  dirs[:]=[d for d in dirs if d not in adapter.SKIP_DIRS and d not in {'external-risk-deps','demo-node'} and not d.endswith(('-env','-venv'))]
  for name in sorted(names):
   p=Path(base)/name
   if p.is_symlink() or not name.endswith(('.jsonl','.jsonl.gz','.parquet','.arrow','.csv','.tsv','.sqlite')):continue
   origin=adapter.origin_of(p);s=p.as_posix();public=any(v in s for v in ('/coverage-hf-','/static-quality-before/')) or name=='production-pilot-fixture.jsonl';private=not public
   if '/finetune-tokens/' in s or p.suffix=='.sqlite':
    disposition='model_token_cache_excluded' if '/finetune-tokens/' in s else 'service_runtime_state_excluded'
    adapter._inventory(store,origin,dict(sha256=sha_file(p),bytes=p.stat().st_size,disposition=disposition,source_rows=0,input_mentions=0,private_local_only=private));continue
   adapter.table_source(store,p,private=private,input_only=private)
   if public and '/annotations/' in s:
    with (gzip.open(p,'rt') if name.endswith('.gz') else p.open()) as f:
     for i,line in enumerate(f,1):store.process(json.loads(line),origin,str(i),private)
 store.db.commit();local_event_sources(store)

def local_event_sources(store):
 """个人事件仅保留中立来源投影；所有学生输出与编码字段排除。"""
 import command_sample_sources as adapter
 blocked={'output','result','response','model_output','risk_probabilities','prediction','predictions','scores','probabilities','argmax','p_benign','p_suspicious','p_malicious','malicious_alert','merged_risk','merged_risk_alert','actions','tokens','windows','logits','heads','model','elapsed_ms','cold_request'}
 def projection(value):
  if isinstance(value,dict):return {k:projection(v) for k,v in value.items() if k not in blocked and not k.startswith('model_')}
  if isinstance(value,list):return [projection(v) for v in value]
  return value
 for (record,) in store.db.execute("SELECT record FROM inventory WHERE origin LIKE 'ShellGuard-deployment-benchmark/.runtime/%'").fetchall():
  item=json.loads(record);origin=item['origin']
  if not item['private_local_only'] or item['disposition'] in ('model_token_cache_excluded','service_runtime_state_excluded') or not origin.endswith(('.jsonl','.jsonl.gz')):continue
  p=ROOT.parent/origin
  if sha_file(p)!=item['sha256']:raise ValueError('local_snapshot_changed')
  with (gzip.open(p,'rt') if p.suffix=='.gz' else p.open()) as f:
   for i,line in enumerate(f,1):
    if line.strip():store.blob('local_event_source_projection',clean(adapter.scrub_cache(projection(json.loads(line)))),origin+'#'+str(i),True)
  item['retained_event_metadata_projection']=True;item['retained_student_predictions']=False;store.db.execute('UPDATE inventory SET record=? WHERE origin=?',(canonical(item),origin))
 store.db.commit()

def gz_view(base,name,rows):
 folder=base/name;folder.mkdir(parents=True,exist_ok=True);files=[];whole=hashlib.sha256();part=[]
 def emit(values,index):
  raw=''.join(canonical(v)+'\n' for v in values).encode();whole.update(raw);p=folder/f'part-{index:05d}.jsonl.gz'
  with p.open('wb') as f:
   with gzip.GzipFile(filename='',mode='wb',fileobj=f,mtime=0) as g:g.write(raw)
  files.append(dict(path=p.relative_to(base).as_posix(),rows=len(values),bytes=p.stat().st_size,sha256=sha_file(p),uncompressed_sha256=sha(raw)))
 for row in rows:
  part.append(row)
  if len(part)>=2000:emit(part,len(files));part=[]
 if part or not files:emit(part,len(files))
 return dict(rows=sum(f['rows'] for f in files),files=files,content_sha256=whole.hexdigest())

def export(store,base,private=False):
 if base.exists():raise ValueError('destination_already_exists')
 base.mkdir(parents=True,mode=0o700)
 usage='local_reference_only' if private else 'reference_only'
 def population():
  return store.db.execute('SELECT * FROM samples WHERE id IN (SELECT sid FROM origins WHERE json_extract(metadata,"$.usage")=?) ORDER BY id',(usage,))
 def origin_rows(sid):
  return [(o,l,json.loads(m)) for o,l,m in store.db.execute('SELECT origin,locator,metadata FROM origins WHERE sid=? ORDER BY origin,locator',(sid,)) if json.loads(m)['usage']==usage]
 def data():
  for sid,payload,ctx,_ in population():
   inp=json.loads(payload);origins=[r[2] for r in origin_rows(sid)]
   old=[]
   if store.db.execute("SELECT 1 FROM sqlite_master WHERE name='existing_links'").fetchone():old.extend(r[0] for r in store.db.execute('SELECT existing_id FROM existing_links WHERE alias=?',(sid,)))
   yield dict(id=sid,input_kind=inp['input_kind'],text=inp.get('text'),executable=inp.get('executable'),argv=inp.get('argv'),context_json=ctx,
              group_ids=sorted({str(r['original_group_id']) for r in origins if r['original_group_id'] is not None}),source_splits=sorted({str(r['original_split']) for r in origins if r['original_split'] is not None}),existing_dataset_ids=sorted(set(old)),usage='local_reference_only' if private else 'reference_only')
 def annotations():
  for sid,*_ in population():
   values=[json.loads(r[0]) for r in store.db.execute('SELECT record FROM observations WHERE sid=? AND private=? ORDER BY oid',(sid,private))]
   yield {'id':sid,'annotations_json':canonical(values)}
 def provenance():
  for sid,*_ in population():
   values=[dict(origin=o,locator=l,**m) for o,l,m in origin_rows(sid)]
   sealed=any(any(word in str(m.get('original_split','')).lower() for word in ('confirmation','holdout','test','reserved','seal')) for _,_,m in origin_rows(sid))
   yield {'id':sid,'source_json':canonical({'records':values,'human_gold':False,'training_ready':False,'source_independence':None,'sealed_source_relationship':sealed})}
 def blobs():
  for sid,kind,content,origins,_ in store.db.execute('SELECT * FROM blobs ORDER BY source_id'):
   selected=[v['origin'] for v in json.loads(origins) if v['private_local_only']==private]
   scoped_kind=canonical([k for k in json.loads(kind) if private or k!='local_event_source_projection'])
   if selected:yield dict(source_id=sid,kind=scoped_kind,content_utf8=content,origins_json=canonical(sorted(set(selected))))
 views={k:gz_view(base,k,v()) for k,v in [('data',data),('annotations',annotations),('provenance',provenance),('source_records',blobs)]}
 inventory=[json.loads(r[0]) for r in store.db.execute('SELECT record FROM inventory ORDER BY origin') if json.loads(r[0])['private_local_only']==private]
 (base/'source_inventory.json').write_text(canonical(inventory)+'\n')
 m=dict(schema='shellguard-command-samples-reference-v1',model_independent=True,reference_only=True,human_gold=False,training_ready=False,
        production_accepted=False,private_local_only=private,main_stage3_unchanged=True,rows=views['data']['rows'],views=views,
        source_inventory_sha256=sha_file(base/'source_inventory.json'),metadata_files=[],source_scope='现存物化输入、原生观察及完整发行包来源；模型视图/编码缓存/逐条学生预测/凭证运行状态不纳通用数据',
        sample_execution=False,new_model_calls=0,source_copies_retained=True)
 schema={'data':{'id':'string','input_kind':'string','text':'nullable string','executable':'nullable string','argv':'nullable list[string]','context_json':'JSON string','group_ids':'list[string]','source_splits':'list[string]','existing_dataset_ids':'list[string]','usage':'string'},'annotations':{'id':'string','annotations_json':'JSON string'},'provenance':{'id':'string','source_json':'JSON string'},'source_records':{'source_id':'string','kind':'JSON list string','content_utf8':'string','origins_json':'JSON list string'}}
 (base/'schema.json').write_text(canonical(schema)+'\n')
 write_readme(base,private)
 m['metadata_files']=[dict(path=name,sha256=sha_file(base/name)) for name in ('README.md','schema.json','source_inventory.json')]
 m['identity']=sha(canonical(m));(base/'manifest.json').write_text(canonical(m)+'\n');print('导出',base.name,m['rows'],{k:v['rows'] for k,v in views.items()},flush=True)

def write_readme(base,private):
 import yaml
 features={'data':[dict(name=n,**({'list':'string'} if n in ('argv','group_ids','source_splits','existing_dataset_ids') else {'dtype':'string'})) for n in ('id','input_kind','text','executable','argv','context_json','group_ids','source_splits','existing_dataset_ids','usage')],
 'annotations':[{'name':'id','dtype':'string'},{'name':'annotations_json','dtype':'string'}], 'provenance':[{'name':'id','dtype':'string'},{'name':'source_json','dtype':'string'}], 'source_records':[{'name':k,'dtype':'string'} for k in ('source_id','kind','content_utf8','origins_json')]}
 names={'data':'samples','annotations':'annotations','provenance':'provenance','source_records':'source_records'}
 header={'license':'other','configs':[{'config_name':names[k],'data_files':[{'split':'unsplit','path':k+'/*.jsonl.gz'}],**({'default':True} if k=='data' else {})} for k in features], 'dataset_info':[{'config_name':names[k],'features':f} for k,f in features.items()]}
 doc='''# 已有命令样本归集参考集

本集汇合现存物化命令、原生教师观察、生成者意见、失败和来源资料，不是新增人工金标或生产验收。原输入按完整类型、边界和context去重；原split、分组、确认关系及全部来源关联保持。source_expectation是生成/构造者意见，不自动成为恶意或正常标签。unknown/null及失败不映射为负例。

四个独立HF配置：samples完整输入；annotations原生观察与来源意见；provenance来源、分组、划分和历史暴露；source_records完整请求/回答/协议/失败/生成响应和许可等来源。不同来源重复观察是出现记录数，不能当作独立教师调用数。目录自包含，旧活动工作树的副本继续保留；source_inventory.json明确覆盖及排除理由。模型专属编码缓存、消费mask、逐条学生预测和凭证不入通用数据。混合记录只保留通用投影并记录原SHA。

shell_source保留完整原文，不执行、不截断；exec_argv保留executable/argv数组，legacy_exec_text表示旧消费视图丢失过参数边界，不能假称可逆恢复。text_fixture保留协议探测输入，不能据此当Shell训练监督。ID为SHA256(canonical({input:完整typed输入,context:原context}))。existing_dataset_ids仅列完整typed输入与context精确相同的已有Stage2/Stage3样本；复用旧来源ID不能证明同文，原来源ID仍保存在provenance。跨表示同义去重不作推断。主Stage2、44761主Stage3及gold均不变，默认根配置仍为stage3。

封存/确认来源只机械搬运身份、观察和原划分；同文train来源不解除封存关系，使用前仍需审计泄漏。未认证来源独立性；旧模型暴露信息不全不能当新盲测。公开数据仅沿用现有私有仓库范围和来源许可，不扩大再分发权限。发行包补齐的完整原文单列当前采集SHA/包MD5与旧inventory关系，不伪装成过去已物化的快照。
'''
 if private:doc+='\n此目录包含已采集的个人/真实宿主输入，仅本机ignored保存，不纳Git或默认共享。\n'
 (base/'README.md').write_text('---\n'+yaml.safe_dump(header,allow_unicode=True,sort_keys=False)+'---\n\n'+doc)

def refresh_local_events(store,cache):
 """仅刷新本轮新建的ignored集合来源视图，主本机集合与输入视图保持。"""
 local_event_sources(store);base=ROOT/'stage3/reference/local_workstation/command_samples';m=json.loads((base/'manifest.json').read_text())
 temp=cache/'local-event-refresh';temp.mkdir()
 def values():
  query="SELECT * FROM blobs b WHERE EXISTS(SELECT 1 FROM json_each(b.origins) o WHERE json_extract(o.value,'$.private_local_only')=1) ORDER BY source_id"
  for sid,kind,content,origins,_ in store.db.execute(query):
   selected=[v['origin'] for v in json.loads(origins) if v['private_local_only']]
   yield dict(source_id=sid,kind=kind,content_utf8=content,origins_json=canonical(sorted(set(selected))))
 m['views']['source_records']=gz_view(temp,'source_records',values())
 (base/'source_records').rename(cache/'pre-event-local-source-records');(temp/'source_records').rename(base/'source_records')
 inventory=[json.loads(r[0]) for r in store.db.execute('SELECT record FROM inventory ORDER BY origin') if json.loads(r[0])['private_local_only']]
 (base/'source_inventory.json').write_text(canonical(inventory)+'\n');m['source_inventory_sha256']=sha_file(base/'source_inventory.json')
 for item in m['metadata_files']:item['sha256']=sha_file(base/item['path'])
 m['identity']=sha(canonical({k:v for k,v in m.items() if k!='identity'}));(base/'manifest.json').write_text(canonical(m)+'\n');print('本地事件投影来源刷新',m['views']['source_records']['rows'],flush=True)

def refresh_input_links(store,cache):
 """来源旧ID不等于相同输入；只按完整typed输入与context连接已有通用池。"""
 for private,base in [(False,ROOT/'stage3/reference/command_samples'),(True,ROOT/'stage3/reference/local_workstation/command_samples')]:
  m=json.loads((base/'manifest.json').read_text());name='local' if private else 'public';temp=cache/('link-'+name);temp.mkdir();stats=Counter()
  def rows():
   for part in m['views']['data']['files']:
    with gzip.open(base/part['path'],'rt') as f:
     for line in f:
      row=json.loads(line);ids=sorted({r[0] for r in store.db.execute('SELECT existing_id FROM existing_links WHERE alias=?',(row['id'],))})
      stats['updated_id_links']+=row['existing_dataset_ids']!=ids;stats['exact_prior_input_matches']+=bool(ids)
      row['existing_dataset_ids']=ids;yield row
  info=gz_view(temp,'data',rows());(base/'data').rename(cache/('pre-links-'+name+'-data'));(temp/'data').rename(base/'data');m['views']['data']=info
  m['prior_input_overlap']=dict(stats,identity_basis='完整typed输入与context的canonical SHA；原始来源ID只作来源关系')
  m['identity']=sha(canonical({k:v for k,v in m.items() if k!='identity'}));(base/'manifest.json').write_text(canonical(m)+'\n');print('完整输入旧池关系',name,dict(stats),flush=True)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--destination',type=Path,default=ROOT/'stage3/reference/command_samples');p.add_argument('--prepare-only',action='store_true');p.add_argument('--resume',action='store_true');p.add_argument('--finish-staged',action='store_true',help='仅用于本次已导出暂存集合的覆盖补齐；旧导出暂存到ignored缓存后原子替换');p.add_argument('--refresh-local-events',action='store_true');p.add_argument('--refresh-input-links',action='store_true');a=p.parse_args();os.umask(0o077)
 cache=ROOT/'.cache/command-samples-import';cache.mkdir(parents=True,exist_ok=True);db=cache/'staging.sqlite'
 checkpoint=cache/'phase.json'
 if a.refresh_input_links:
  assert json.loads(checkpoint.read_text())['phase']=='complete'
  s=Store.__new__(Store);s.db=sqlite3.connect(db);refresh_input_links(s,cache);s.db.close();return
 if a.refresh_local_events:
  assert json.loads(checkpoint.read_text())['phase']=='complete'
  s=Store.__new__(Store);s.db=sqlite3.connect(db);refresh_local_events(s,cache);s.db.close();return
 if a.finish_staged:
  s=Store.__new__(Store);s.db=sqlite3.connect(db)
  assert s.db.execute('SELECT state FROM command_sample_adapter_run').fetchone()[0]=='complete'
  destinations=[a.destination.resolve(),ROOT/'stage3/reference/local_workstation/command_samples']
  for destination in destinations:assert json.loads((destination/'manifest.json').read_text())['schema']=='shellguard-command-samples-reference-v1'
  # 上一次完整导出已处理这些pending；其未绑定原文已在source_records保留。
  s.db.execute('DELETE FROM pending');s.db.commit();runtime_sources(s);resolve_pending(s);enforce_privacy(s);finalize_sources(s)
  prepared=[cache/'final-public',cache/'final-local']
  for path,private in zip(prepared,[False,True]):export(s,path,private)
  for destination,path,name in zip(destinations,prepared,['pre-final-public','pre-final-local']):
   destination.rename(cache/name);path.rename(destination)
  checkpoint.write_text(canonical({'phase':'complete','importer_sha256':sha_file(Path(__file__)),'scope':'all_materialized_sources','new_model_calls':0})+'\n');s.db.close();return
 if a.resume:
  if not db.exists() or not checkpoint.exists() or json.loads(checkpoint.read_text())['phase']!='base_sources_complete':raise ValueError('not_a_complete_base_checkpoint')
  s=Store.__new__(Store);s.db=sqlite3.connect(db)
 else:
  if db.exists():raise ValueError('staging_exists_do_not_overwrite')
  s=Store(db);existing_ids(s);input_files(s);native_files(s);distro_full_sources(s)
  checkpoint.write_text(canonical({'phase':'base_sources_complete','importer_sha256':sha_file(Path(__file__))})+'\n')
 if a.prepare_only:s.db.close();return
 from command_sample_sources import collect
 collect(s);runtime_sources(s);resolve_pending(s);enforce_privacy(s);finalize_sources(s)
 export(s,a.destination.resolve());export(s,ROOT/'stage3/reference/local_workstation/command_samples',True);s.db.close()
if __name__=='__main__':main()
