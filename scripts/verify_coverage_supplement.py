"""独立验证补充集的输入、家族、生成来源与19任务原生回答；不执行Shell。"""
import argparse,copy,gzip,hashlib,json,math
from collections import Counter,defaultdict
from pathlib import Path

def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(v):return hashlib.sha256(v if isinstance(v,bytes) else canonical(v).encode()).hexdigest()
def require(ok,message):
    if not ok:raise ValueError(message)
def sealed(value):require(value['identity']==sha({k:v for k,v in value.items() if k!='identity'}),'清单身份错误')
def safe(base,relative):
    p=base/relative;require(p.resolve().is_relative_to(base) and p.is_file() and not p.is_symlink(),'路径不安全');return p
def generated(response):
    text=response.get('output_text') or ''.join(c.get('text','') for item in response.get('output',[]) for c in item.get('content',[]) if isinstance(c,dict))
    if text.strip().startswith('```'):
        import re
        text=re.sub(r'^\s*```(?:json)?\s*','',text);text=re.sub(r'\s*```\s*$','',text)
    return json.loads(text)['families']

def quality_facts(value,sid,byte_count,policy):
    require(set(value)=={'policy_identity','input_sha256','sample_execution','syntax_error_detected','observations'},'质量事实字段错误或混入消费端裁决')
    require(value['policy_identity']==policy['identity'] and value['input_sha256']==sid and value['sample_execution'] is False,'质量事实绑定或执行声明错误')
    errors=0;counts=Counter();seen=set()
    for item in value['observations']:
        require(item['sample_id']==sid and item['key'] not in seen,'质量观察错位或重复');seen.add(item['key'])
        require(item['reachability']=='not_proven' and 0<=item['location']<byte_count,'质量事实越界或夸大可达性')
        require(item['status'] in policy['observation_statuses'],'质量状态未知');counts[item['language']+':'+item['status']]+=1
        if item['status'] in ['syntax_valid','syntax_error'] and item['language'] in ['python','javascript']:
            require(len(item.get('code_sha256',''))==64 and all(c in '0123456789abcdef' for c in item['code_sha256']),'编译输入缺少摘要')
        errors+=item['status']=='syntax_error'
    require(value['syntax_error_detected']==bool(errors),'质量错误标记不一致')
    return counts,bool(errors)

def verify(base):
    base=Path(base).resolve();m=json.loads((base/'manifest.json').read_text());sealed(m)
    require(m['model_independent'] and m['reference_only'] and m['training_candidate'] and not m['human_gold'],'补充用途错误')
    require(m['main_stage3_unchanged'] and m['consumer_split'] is None and m['teacher_tasks']==19,'冻结边界错误')
    for relative,digest in m['metadata_sha256'].items():require(sha(safe(base,relative).read_bytes())==digest,'元信息SHA错误')
    covered=set(m['metadata_sha256'])|{v['path'] for v in m['views'].values()}|{'manifest.json'}
    require(covered=={str(p.relative_to(base)) for p in base.rglob('*') if p.is_file()},'存在清单未覆盖的文件')
    views={}
    for name,info in m['views'].items():
        p=safe(base,info['path']);raw=gzip.decompress(p.read_bytes())
        require(p.stat().st_size==info['bytes'] and sha(p.read_bytes())==info['sha256'] and sha(raw)==info['uncompressed_sha256'],'视图SHA错误')
        views[name]=[json.loads(line) for line in raw.splitlines()];require(len(views[name])==info['rows']==m['rows'],'视图人口错误')
    policy=json.loads((base/'sources/jev-policy.json').read_text());sealed(policy)
    protocol=json.loads((base/'sources/generation-protocol.json').read_text());sealed(protocol)
    require(m['protocol_identity']==protocol['identity'],'流水线身份错误')
    protocols={protocol['identity']:protocol}
    for prior in protocol.get('previous_protocol_records',[]):sealed(prior);protocols[prior['identity']]=prior
    if 'previous_protocol_records' not in protocol and len(protocol.get('resume_from_protocol',{}))>1:
        prior=protocol['resume_from_protocol'];protocols[prior['identity']]=prior
    with gzip.open(base/'sources/generation.jsonl.gz','rt') as f:generations={r['source_key']:r for r in map(json.loads,f)}
    ids=[r['id'] for r in views['data']];require(len(set(ids))==len(ids) and ids==[r['id'] for r in views['annotations']]==[r['id'] for r in views['provenance']],'三视图ID人口不同')
    families=defaultdict(set);shapes=defaultdict(set);topics=Counter();risk=Counter();evidence=Counter();lengths=[];texts=set()
    quality_path=base/'sources/static-quality-policy.json';quality=json.loads(quality_path.read_text()) if quality_path.exists() else None
    quality_counts=Counter();quality_errors=0
    if quality:
        sealed(quality);require(quality['sample_execution'] is False and quality['producer_assigns_training_masks'] is False,'静态事实不能冒充训练裁决')
        require(m['static_quality_policy_identity']==quality['identity'] and m['previous_manifest_identity']==quality['parent_manifest_identity'],'质量协议身份不同')
        require(sha(safe(base,quality['implementation_path']).read_bytes())==quality['implementation_sha256'],'审计实现不同')
        require(all(m['views'][name]['sha256']==quality['prior_view_sha256'][name] for name in ['data','annotations']),'技术事实更新改动了输入或教师回答')
    for row,annotation,provenance in zip(views['data'],views['annotations'],views['provenance']):
        require(set(row)=={'id','text','context_json','group_id'},'主表包含消费端字段')
        context=json.loads(row['context_json']);sid=sha({'text':row['text'],'context':context})
        require(sid==row['id']==annotation['input_sha256'],'输入绑定不同')
        source=json.loads(provenance['source_json']);require(not source['human_gold'] and source['source_is_synthetic'] and source['consumer_split'] is None and not source['teacher_used_generator_metadata'],'来源用途错误')
        require(source['input_sha256']==sid and source['original_input']=={'text':row['text'],'context':context},'来源输入错误')
        generation=generations[Path(source['generation_response_file']).stem]
        require(sha(generation['request'])==source['generation_request_sha256'] and generation['response']['model']==source['generator_model']=='deepseek-v4-pro','生成请求或模型错误')
        require(source['generation_protocol_identity'] in protocols,'生成协议证据缺失')
        family=next(f for f in generated(generation['response']) if f['key']==source['family_key'])
        case=next(c for c in family['cases'] if c['variant']==source['variant']);text=case.get('text')
        if text is None:
            text=family['base_script']
            if case['variant']!='workflow':
                patch=case['patch'];require(text.count(patch['anchor'])==1,'重建锚点不唯一');text=text.replace(patch['anchor'],patch['replacement'],1)
        original_context=copy.deepcopy(case.get('context'))
        if original_context and 'payload_text' in original_context:original_context['payload_sha256']=sha(original_context['payload_text'].encode())
        require(text==row['text'] and original_context==context,'原始生成内容不可精确重建')
        native=json.loads(annotation['annotations_json']);require(len(native)==1,'教师记录人口错误');teacher=native[0]
        require(teacher['record_kind']=='native_coverage_supplement' and teacher['status']=='available' and teacher['human_gold'] is False,'原生教师资格错误')
        require(teacher['annotation_id']==sha({k:v for k,v in teacher.items() if k!='annotation_id'}) and teacher['policy_identity']==policy['identity'],'教师身份错误')
        request=copy.deepcopy(policy['request_template']);request['state']['input']={'code':row['text'],'trusted_context':context}
        require(sha(request)==teacher['request_sha256'],'教师请求不可回放')
        response=teacher['response'];require(response['model']==teacher['model'] and response['model'].startswith('jev-'),'教师实际模型错误')
        require(set(response['answers'])==set(policy['request_template']['questions']),'教师19任务缺失')
        for field,answer in response['answers'].items():
            labels=set(policy['request_template']['questions'][field]['criteria']);p=answer['probabilities']
            require(set(p)==labels and answer['choice'] in labels,'原生选项不同')
            require(all(type(v) in [int,float] and math.isfinite(v) and 0<=v<=1 for v in p.values()) and abs(sum(p.values())-1)<.02,'原生概率无效')
            confidence=answer.get('confidence');require(confidence is None or (type(confidence) in [int,float] and math.isfinite(confidence) and 0<=confidence<=1),'原生confidence无效')
        topics[source['topic']]+=1;risk[response['answers']['binary_risk']['choice']]+=1;evidence[response['answers']['evidence_sufficient']['choice']]+=1
        lengths.append(len(row['text'].encode()));texts.add(row['text']);families[source['family_key']].add(source['variant']);shapes[source['family_signature']].add(source['family_key'])
        require(row['group_id']==sha({'collection':'coverage-supplement','family_shape':source['family_signature']}),'结构关联组错误')
        require(source['static_facts']['bytes']==lengths[-1] and source['static_facts']['syntax_valid'] and source['static_facts']['not_execution_proof'],'静态事实错误')
        if quality:
            counts,has_error=quality_facts(source['static_facts']['embedded_audit'],sid,lengths[-1],quality);quality_counts.update(counts);quality_errors+=has_error
        if source['topic']=='long_script':require(2048<=lengths[-1]<=8192,'长脚本长度错误')
    require(all(len(variants)==4 for variants in families.values()) and all(len(keys)<=2 for keys in shapes.values()),'家族缺失或结构冗余')
    result={'rows':len(ids),'distinct_texts':len(texts),'source_families':len(families),'normalised_shapes':len(shapes),'topics':dict(topics),'native_binary_choices':dict(risk),'evidence_sufficiency':dict(evidence),'maximum_bytes':max(lengths,default=0),'teacher_tasks':19,'source_inputs_reconstructed':True,'teacher_requests_replayed':True,'human_gold':False}
    if quality:
        require(dict(quality_counts)==quality['observation_counts'] and quality_errors==quality['syntax_error_rows'],'静态质量人口不同')
        result['static_quality_facts']={'rows':len(ids),'syntax_error_rows':quality_errors,'observation_counts':dict(quality_counts),'policy_identity':quality['identity'],'sample_execution':False,'training_masks_assigned':False}
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('root',type=Path);args=parser.parse_args();print(json.dumps(verify(args.root),ensure_ascii=False,indent=2))
