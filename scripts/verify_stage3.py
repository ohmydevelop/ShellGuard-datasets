#!/usr/bin/env python3
"""验证原始层保真及无生产阈值；不依赖模型、解析器或标注运行队列。"""
import argparse,collections,copy,gzip,hashlib,json,math
from itertools import zip_longest
from pathlib import Path
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(v):return hashlib.sha256(v.encode() if isinstance(v,str) else v).hexdigest()
def require(ok,message):
 if not ok:raise ValueError(message)
def rows(base,info):
 n=0;whole=hashlib.sha256()
 for part in info['files']:
  p=base/part['path'];require(p.resolve().is_relative_to(base.resolve()) and not p.is_symlink(),'原始层路径越界');require(p.stat().st_size==part['bytes'] and sha(p.read_bytes())==part['sha256'],'原始层分片身份不符');local=0;digest=hashlib.sha256()
  with gzip.open(p,'rb') as f:
   for line in f:
    require(line.endswith(b'\n'),'原始层JSONL不完整');n+=1;local+=1;digest.update(line);whole.update(line);yield json.loads(line)
  require(local==part['rows'] and digest.hexdigest()==part['uncompressed_sha256'],'原始层解压身份不符')
 require(n==info['rows'] and whole.hexdigest()==info['content_sha256'],'原始层人口或整体身份不符')
def full_jev(record,actions):
 if record['status']!='available' or not str(record['model']).startswith('jev-') or record['record_kind'] not in ['native_classification','stored_classification','native_completion']:return False
 answers=(record.get('response') or {}).get('answers')
 if not isinstance(answers,dict) or set(answers)!={'verdict',*actions}:return False
 for field,a in answers.items():
  if not isinstance(a,dict) or not isinstance(a.get('probabilities'),dict):return False
  p=a['probabilities'];allowed=[{'benign','suspicious','malicious','unknown'}] if field=='verdict' else [{'yes','no'},{'yes','no','unknown'}]
  if set(p) not in allowed or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in p.values()) or abs(sum(p.values())-1)>.02:return False
 return True
def verify_binary(record,row,base):
 require(record['status']=='available' and record['task']=='binary_risk','二分类任务身份错误')
 require(record['source']=={'id':row['id'],'input_sha256':sha(canonical({'text':row['text'],'context':row['context']}))},'二分类输入错位')
 protocol=json.loads((base/'policies'/(record['policy']['id']+'.json')).read_text())
 require(sha(canonical(protocol))==record['policy']['id'] and protocol['task']=='binary_risk','二分类协议身份错误')
 request=copy.deepcopy(protocol['request_template']);request['state']['input']={'code':row['text'],'trusted_context':row['context']}
 require(sha(canonical(request))==record['metadata']['request_sha256'],'二分类请求不可回放')
 response=record['response'];require(str(record['model']).startswith('jev-') and record['model']==response['model'],'二分类实际模型错误')
 require(set(response['answers'])=={'binary_risk','evidence_sufficient'},'二分类回答任务错误')
 for name,labels in [('binary_risk',{'non_malicious','malicious'}),('evidence_sufficient',{'yes','no'})]:
  a=response['answers'][name];p=a['probabilities']
  require(a['choice'] in labels and set(p)==labels,'二分类选项或原生概率字段错误')
  require(all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in p.values()) and abs(sum(p.values())-1)<=.02,'二分类原生概率无效')
def verify(base):
 base=Path(base).resolve();m=json.loads((base/'manifest.json').read_text());require(m['schema']=='shellguard-stage3-observations-v1' and m['model_independent'] and m['partitioning']=='unsplit','通用层身份不符')
 require(m['producer_applies_confidence_threshold'] is False and m['producer_assigns_final_training_labels'] is False and m['producer_drops_samples_for_training_policy'] is False,'通用层不得包含训练裁决')
 actions=json.loads((base/'taxonomy.json').read_text())['actions'];require(json.loads((base/'taxonomy.json').read_text())['threshold_owner']=='consumer','阈值所有权错误')
 for item in m['metadata_files']:
  p=base/item['path'];require(p.resolve().is_relative_to(base) and p.stat().st_size==item['bytes'] and sha(p.read_bytes())==item['sha256'],'原始层元信息身份不符')
 counts=collections.Counter();models=collections.Counter();kinds=collections.Counter();seen=set();groups=collections.defaultdict(list);relations={};input_ids=set();text_ids=set();supplemental=0;native_choices_preserved=0;missing_ids=[];observations=collections.defaultdict(lambda:{'records':0,'fields':collections.defaultdict(lambda:collections.defaultdict(collections.Counter))})
 for row,annotation,provenance in zip_longest(rows(base,m['data']),rows(base,m['annotations']),rows(base,m['provenance'])):
  require(row is not None and annotation is not None and provenance is not None,'原始三视图人口不齐');sid=row['id'];require(set(row)=={'id','text','context','group_id'} and sid not in seen,'通用主表不得含最终标签或重复ID');seen.add(sid)
  require(annotation['id']==provenance['id']==sid,'原始层按ID连接失败');d=json.loads(provenance['source_json']);input_sha=sha(canonical({'text':row['text'],'context':row['context']}));require(annotation['input_sha256']==d['input_sha256']==input_sha,'原始层输入未严格绑定')
  input_ids.add(input_sha);text_ids.add(sha(row['text']));source=d['source'];require(source['manifest_sha256']==m['source_snapshots'][source['dataset']],'原始来源清单不符');original={'id':sid,'text':row['text'],'context':d['source_context'],'labels':d['historical_source_labels'],'group_id':d['source_group_id']};require(sha(canonical(original))==source['row_sha256'] and sha(canonical(d['source_record']))==source['provenance_sha256'],'来源原记录不可回放')
  ctx=json.loads(canonical(d['source_context']))
  if ctx is not None:
   ctx.setdefault('process',None);ctx.setdefault('authorization',None)
   if ctx['authorization']:ctx['authorization']['operations']=sorted(set(ctx['authorization']['operations']))
   if not any(v is not None for v in ctx.values()):ctx=None
  require(ctx==row['context'],'原始上下文被改变');counts['samples']+=1;counts['parse_error_observed']+=d['parse_facts']['has_error'];counts['historical_training_view_member']+=bool(d['historical_consumer_views']);groups[row['group_id']].append(sid);
  for key in d['relation_keys']:
   require(key not in relations or relations[key]==row['group_id'],'同一原关系跨组');relations[key]=row['group_id']
  annotations=json.loads(annotation['annotations_json']);require(isinstance(annotations,list),'原始标注不是列表');complete=any(full_jev(r,actions) for r in annotations);counts['full_jev_classification_available']+=complete;annotation_ids=set()
  if not complete:missing_ids.append(sid)
  for record in annotations:
   response=record.get('response')
   if isinstance(response,dict) and isinstance(response.get('answers'),dict):
    key=canonical({'model':record['model'],'record_kind':record['record_kind'],'policy_id':(record.get('policy') or {}).get('id')});item=observations[key];item['records']+=1
    for name,answer in response['answers'].items():
     if isinstance(answer,dict):
      for reported in ['choice','value']:
       if reported in answer:item['fields'][name][reported][answer[reported] if isinstance(answer[reported],str) else canonical(answer[reported])]+=1
   identity=record['annotation_id'];require(identity not in annotation_ids and sha(canonical({k:v for k,v in record.items() if k!='annotation_id'}))==identity,'原始标注被改写或重复');annotation_ids.add(identity);models[record['model'] or 'not_recorded']+=1;kinds[record['record_kind']]+=1
   if record['record_kind']=='native_binary_risk':verify_binary(record,row,base)
   if record['record_kind']=='native_completion':
    supplemental+=1;require(record['source']['id']==sid and record['source']['input_sha256']==input_sha,'新增原始响应错位')
    protocol=json.loads((base/'policies'/(record['policy']['id']+'.json')).read_text());require(sha(canonical(protocol))==record['policy']['id'],'新增标注协议身份错误');request=copy.deepcopy(protocol['request_template']);request['state']['input']['code']=row['text'];request['state']['input']['trusted_context']=row['context'];request['state']['syntax_observations']=d['parse_facts'];require(sha(canonical(request))==record['metadata']['request_sha256'],'原始请求不可独立回放')
    require(record['model']==(record['response'].get('model') if isinstance(record.get('response'),dict) else None),'实际模型不得冒充请求别名')
    if record['status']=='available':require(full_jev(record,actions),'新增完整概率记录格式不符')
   if record['record_kind']=='native_verdict_review':
    require(record['source']['input_sha256']==input_sha,'风险复标输入错位');protocol=json.loads((base/'policies'/(record['policy']['id']+'.json')).read_text());require(sha(canonical(protocol))==record['policy']['id'],'历史风险协议身份错误')
    if 'request_template' in protocol:
     request=copy.deepcopy(protocol['request_template']);request['state']['input']['code']=row['text'];request['state']['input']['trusted_context']=row['context'];request['state']['parse_observations']=record['metadata']['request_parse_observations'];require(sha(canonical(request))==record['metadata']['request_sha256'],'历史风险请求不可独立回放')
   if record['record_kind'] in ['evidence_and_ground','stored_hard_annotation','model_reference','historical_label_metadata']:
    saved=d['source_record'];label=saved.get('source',{}).get('label_provenance',{});teacher_models=label.get('models',{})
    if record['record_kind']=='evidence_and_ground':expected=saved['source']['review']['models'][record['model']]['evidence_and_ground']
    elif record['record_kind']=='historical_label_metadata':expected=label
    elif record['record_kind']=='model_reference' and isinstance(teacher_models.get('name'),str):expected=teacher_models
    else:expected=teacher_models[record['model']]
    require(record['response']==expected,'原始证据/硬标签/教师引用被改写')
   if record['record_kind'] in ['native_classification','stored_classification']:
    require(record['source']['dataset']==source['dataset'] and record['source']['id']==sid and record['source']['row_sha256']==source['row_sha256'],'原教师记录来源错位')
    saved=d['source_record']
    if record['record_kind']=='native_classification':expected=saved['raw_jev_answers']
    else:expected=saved['source']['review']['models'][record['model']]['classification']
    require((record['response'] is None and expected is None) or (isinstance(record['response'],dict) and record['response'].get('answers')==expected),'原始choice/value/probabilities/confidence被覆盖或过滤')
    for answer in (expected or {}).values():
     if 'choice' in answer:native_choices_preserved+=1
  for history in d['historical_consumer_views']:require(history['kind']=='historical_consumer_profile_not_raw_teacher_output','历史训练标签冒充原始预测')
 require(all(sha(canonical(sorted(ids)))==g for g,ids in groups.items()),'全来源关系闭包不完整')
 counts['missing_full_jev_classification']=counts['samples']-counts['full_jev_classification_available'];counts['restored_outside_historical_training_view']=counts['samples']-counts['historical_training_view_member']
 require(dict(counts)==m['counts'] and dict(models)==m['annotation_models'] and dict(kinds)==m['annotation_record_kinds'],'通用层统计不可回放');require(sum(1 for _ in rows(base,m['source_cases']))==744,'正反来源记录缺失')
 coverage=json.loads((base/'coverage.json').read_text())
 if 'missing_full_jev_ids' in coverage:require(coverage['missing_full_jev_ids']==missing_ids,'缺概率ID列表不完整')
 if 'distinct_input_sha256' in coverage:require(coverage['distinct_input_sha256']==len(input_ids) and coverage['distinct_text_sha256']==len(text_ids) and coverage['exact_duplicate_input_extra_rows']==len(seen)-len(input_ids),'完全重复输入的事实计数不符')
 if 'reported_answer_distributions' in coverage:require(coverage['reported_answer_distributions']==[{'protocol':json.loads(k),**v} for k,v in sorted(observations.items())],'原始分布统计不可回放')
 require(counts['samples']>0 and counts['missing_full_jev_classification']==0,'最终数据必须具备100%完整Jev风险及16行为概率')
 return {'passed':True,'samples':len(seen),'full_jev_classification_available':counts['full_jev_classification_available'],'missing_full_jev_classification':0,'source_evidence_replayed':True,'request_templates_replayed':True,'supplemental_response_records':supplemental,'producer_threshold':None,'final_training_labels_assigned':False}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);a=p.parse_args();print(json.dumps(verify(a.root),ensure_ascii=False,indent=2))
