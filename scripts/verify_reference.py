#!/usr/bin/env python3
"""校验独立参考配置；不晋升训练集、不执行Shell、不依赖原工作树。"""
import argparse,gzip,hashlib,json,importlib.util
from pathlib import Path
from itertools import zip_longest

FORBIDDEN={'input_ids','attention_mask','special_tokens_mask','token_type_ids','position_ids','token_length','code_tokens','context_tokens','tokenizer','tokenizer_identity','verdict_label','verdict_mask','action_labels','action_mask','risk_label','risk_mask'}
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def require(ok,message):
    if not ok:raise ValueError(message)
def reject(x):
    if isinstance(x,dict):
        require(not FORBIDDEN.intersection(x),'参考样本混入编码或数字头投影')
        for v in x.values():reject(v)
    elif isinstance(x,list):
        for v in x:reject(v)
def rows(base,info):
    total=0
    for item in info['files']:
        p=base/item['path'];require(p.resolve().is_relative_to(base.resolve()) and p.is_file() and not p.is_symlink(),'参考分片路径无效')
        require(p.stat().st_size==item['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256'],'参考压缩分片身份改变')
        raw=gzip.decompress(p.read_bytes());require(hashlib.sha256(raw).hexdigest()==item['uncompressed_sha256'],'参考原文身份改变');lines=raw.splitlines();require(len(lines)==item['rows'],'参考分片行数不符')
        for line in lines:
            x=json.loads(line);reject(x);total+=1;yield x
    require(total==info['rows'],'参考总行数不符')
def verify(root):
    root=Path(root).resolve();summary={};actions=json.loads((root/'stage3/taxonomy.json').read_text())['actions']
    base=root/'stage2/reference';m=json.loads((base/'manifest.json').read_text());require(m['model_independent'] and not m['training_ready'],'参考资格不符');seen=set()
    for x in rows(base,m['views']['data']):
        require(set(x)=={'id','text','group_id','source_split','usage'} and x['id'] not in seen,'通用参考字段或ID不符');seen.add(x['id']);require(x['source_split']=='validation' and x['usage']=='retention_evaluation_only','通用保留参考边界改变');require(x['group_id']=='sha256:'+hashlib.sha256(x['text'].encode()).hexdigest(),'通用分组不匹配')
    require(len(seen)==m['rows'],'通用参考人口不符');summary['stage2_reference']={'rows':len(seen),'usage':'retention_evaluation_only'}
    base=root/'stage3/reference';m=json.loads((base/'manifest.json').read_text());require(m['model_independent'] and not m['training_ready'] and not m['human_gold'],'分类参考不得晋升');sources={s['name']:s for s in m['sources']};line_sets={s:set() for s in sources};seen=set();new=0
    for x,a,p in zip_longest(*(rows(base,m['views'][k]) for k in ['data','annotations','provenance'])):
        require(x is not None and a is not None and p is not None and x['id']==a['id']==p['id'],'参考三视图连接失败');sid=x['id'];require(sid not in seen,'参考ID重复');seen.add(sid)
        require(set(x)=={'id','text','context_json','source_groups','source_splits','primary_ids','usage'} and x['usage']=='reference_only','参考字段或用途不符')
        context=json.loads(x['context_json']);require(sid=='ref-'+hashlib.sha256(canonical({'text':x['text'],'context':context}).encode()).hexdigest(),'参考输入SHA不匹配')
        for key in ['source_groups','source_splits','primary_ids']:require(x[key]==sorted(set(x[key])) and all(isinstance(v,str) for v in x[key]),'参考关系未保全')
        annotations=json.loads(a['annotations_json']);provenance=json.loads(p['source_json']);reject(annotations);reject(provenance);require(len(annotations)==len(provenance),'源标签/来源未对应');splits=set()
        for label,source in zip(annotations,provenance):
            name,n=source['source'],source['line'];require(name in sources and n not in line_sets[name] and 1<=n<=sources[name].get('scanned_rows',sources[name]['rows']),'源记录丢失或重复');line_sets[name].add(n)
            require(label['source']==name and label['line']==n and label['human_gold'] is False,'教师来源身份错误');require(label['kind']==sources[name]['kind'],'标签类型被改变')
            value=label['labels'];require(value.get('risk') in {None,'risky','not_risky'} and value.get('verdict') in {None,'benign','suspicious','malicious'},'参考标签越界')
            if 'actions' in value:require(set(value['actions'])==set(actions) and all(v is None or type(v) is bool for v in value['actions'].values()),'未知行为被错误投影')
            splits.add(name+':'+(source['source_split'] or 'unsplit'))
        require(splits==set(x['source_splits']),'原评测split丢失');new+=not bool(x['primary_ids'])
    require(len(seen)==m['rows'] and new==m['new_inputs_not_in_primary'],'分类参考人口不符')
    for name,s in sources.items():
        require(len(line_sets[name])==s['rows'],'源行未全部迁入：'+name)
        if 'source_line_numbers' in s:require(line_sets[name]==set(s['source_line_numbers']),'选择源行不符：'+name)
    require(sum(map(len,line_sets.values()))==m['source_rows'],'源记录总数不符')
    summary['stage3_reference']={'rows':len(seen),'source_rows':m['source_rows'],'new_inputs_not_in_primary':new,'training_ready':False}
    # 冻结边界是数据事实；只存文本SHA和连接，不复制主池原文。
    if 'reservations' in m['views']:
        known={}
        for stage in ['stage2','stage3']:
            for path in (root/stage/'data').glob('*.gz'):
                with gzip.open(path,'rt') as f:
                    for line in f:
                        row=json.loads(line);known[stage+':'+row['id']]=hashlib.sha256(row['text'].encode()).hexdigest()
        for row in rows(base,m['views']['data']):known['reference:'+row['id']]=hashlib.sha256(row['text'].encode()).hexdigest()
        reserved=set();counts={}
        for row in rows(base,m['views']['reservations']):
            require(set(row)=={'id','text_sha256','source_sample_id','source_split','linked_ids','usage'} and row['usage']=='frozen_text_reservation','隔离关系字段不符')
            require(row['id'] not in reserved and row['linked_ids']==sorted(set(row['linked_ids'])) and row['linked_ids'],'隔离关系重复或未连接');reserved.add(row['id'])
            require(all(known.get(k)==row['text_sha256'] for k in row['linked_ids']),'隔离关系连接了不同文本')
            counts[row['source_split']]=counts.get(row['source_split'],0)+1
        require(counts==m['reservation_source']['split_counts'] and len(reserved)==m['reservation_source']['rows'],'原冻结人口未保全')
        summary['frozen_reservations']={'rows':len(reserved),'splits':counts}
    if 'engineering' in m['views']:
        seen_engineering=set();counts={}
        for row in rows(base,m['views']['engineering']):
            original=json.loads(row['source_json']);labels=json.loads(row['labels_json']);reject(original);reject(labels)
            require(row['id'] not in seen_engineering and row['id']==row['language']+':'+original['id'],'工程样本身份不符');seen_engineering.add(row['id'])
            require(row['text']==original['code'] and row['source_split']==original['split'] and row['group_id']==original['group_id'],'工程原文/冻结关系改变')
            require(row['usage']=='engineering_only' and original['label_origin']=='engineering' and labels=={'risk':original['risk'],'risk_policy_id':original['risk_policy_id'],'label_origin':'engineering'},'工程标签不得晋升')
            require(json.loads(row['context_json'])=={'runtime':original.get('runtime'),'trusted_context':original.get('trusted_context')},'工程上下文丢失')
            counts[row['language']]=counts.get(row['language'],0)+1
        require(counts=={s['language']:s['rows'] for s in m['engineering_sources']},'工程样本人口不完整');summary['engineering_reference']={'rows':len(seen_engineering),'languages':counts,'training_ready':False}
    if 'bash_protocol_splits' in m['views']:
        actual={};seen_protocol=set()
        for row in rows(base,m['views']['bash_protocol_splits']):
            require(row['id'] not in seen_protocol and row['sample_id'] in known,'Bash冻结人口未连接当前原文');seen_protocol.add(row['id'])
            require(row['usage']=='historical_frozen_consumer_split' and row['source_split'] in {'train','development','test','holdout'},'Bash冻结用途或split丢失')
            labels=json.loads(row['labels_json']);reject(labels);require(labels['origin']=='historical_consumer_projection_not_raw_teacher','消费端目标不能冒充原始教师')
            require(labels['verdict'] in {None,'benign','suspicious','malicious'} and set(labels['actions'])==set(actions) and all(v is None or type(v) is bool for v in labels['actions'].values()),'命名目标或未知行为错误')
            target=labels.get('risk_target');require(target is None or type(target) in {int,float} and 0<=target<=1,'原风险目标越界')
            key=(row['protocol'],row['source_split']);actual[key]=actual.get(key,0)+1
        expected={}
        for source in m['bash_protocol_sources']:
            for split,n in source['splits'].items():expected[(source['protocol'],split)]=n
        require(actual==expected,'Bash原冻结人口改变');summary['bash_protocol_splits']={'records':len(seen_protocol),'not_additional_samples':True,'original_test':actual[('original-classification','test')]}
    if 'bash_workload' in m['views']:
        count=0;ids=set()
        for row in rows(base,m['views']['bash_workload']):
            require(row['id'] not in ids and row['usage']=='performance_workload_only','Bash性能输入身份错误');ids.add(row['id']);count+=1
            require(known.get(row['sample_id'])==hashlib.sha256(row['text'].encode()).hexdigest(),'性能输入连接不同文本');reject(json.loads(row['context_json']))
        require(count==m['bash_workload_source']['rows'],'性能输入丢失');summary['bash_workload']={'rows':count,'training_ready':False}
    semantic=root/'stage3/reference/semantic_contrasts'
    if semantic.exists():
        spec=importlib.util.spec_from_file_location('semantic_reference',Path(__file__).with_name('verify_semantic_reference.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        summary['semantic_contrasts']=module.verify(semantic)
    coverage=root/'stage3/reference/coverage_supplement'
    if coverage.exists():
        spec=importlib.util.spec_from_file_location('coverage_reference',Path(__file__).with_name('verify_coverage_supplement.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        summary['coverage_supplement']=module.verify(coverage)
    commands=root/'stage3/reference/command_samples'
    if commands.exists():
        spec=importlib.util.spec_from_file_location('command_reference',Path(__file__).with_name('verify_command_samples.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        summary['command_samples']=module.verify(commands)
    return summary
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);a=p.parse_args();print(json.dumps(verify(a.root),ensure_ascii=False,indent=2))
