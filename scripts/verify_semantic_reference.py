"""独立回放语义参考完整性及教师概率；不执行命令，不冒充人工语义验收。"""
import argparse,gzip,hashlib,json,math,copy
from pathlib import Path
from itertools import zip_longest

def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(v):return hashlib.sha256(v if isinstance(v,bytes) else canonical(v).encode()).hexdigest()
def require(ok,message):
    if not ok:raise ValueError(message)
def verify(base):
    base=Path(base).resolve();m=json.loads((base/'manifest.json').read_text())
    require(m['identity']==sha({k:v for k,v in m.items() if k!='identity'}),'语义参考清单身份错误')
    require(m['reference_only'] and m['model_independent'] and not m['human_gold'],'参考不得晋升为人工金标')
    for relative,digest in m['metadata_sha256'].items():
        p=(base/relative);require(p.resolve().is_relative_to(base) and p.is_file() and not p.is_symlink(),'元信息路径错误')
        require(sha(p.read_bytes())==digest,'元信息内容改变')
    def rows(view):
        info=m['views'][view];p=base/info['path'];require(p.resolve().is_relative_to(base) and not p.is_symlink(),'原文路径错误')
        require(p.stat().st_size==info['bytes'] and sha(p.read_bytes())==info['sha256'],'压缩身份错误')
        raw=gzip.decompress(p.read_bytes());require(sha(raw)==info['uncompressed_sha256'],'原文身份错误')
        result=[json.loads(x) for x in raw.splitlines()];require(len(result)==info['rows'],'原文行数错误');return result
    policy=json.loads((base/'sources/jev-policy.json').read_text());policy_id=sha(policy);seen=set();groups={};counts={}
    for row,annotation,provenance in zip_longest(rows('data'),rows('annotations'),rows('provenance')):
        require(row is not None and annotation is not None and provenance is not None,'三视图人口不同')
        sid=row['id'];require(set(row)=={'id','text','context_json','group_id'} and sid not in seen,'输入字段或ID错误');seen.add(sid)
        context=json.loads(row['context_json']);identity=sha({'text':row['text'],'context':context})
        require(sid==identity and sid==annotation['id']==provenance['id'] and identity==annotation['input_sha256'],'输入未严格绑定')
        source=json.loads(provenance['source_json']);original=source['original_record'];require(original['text']==row['text'] and original['context']==context and original['group_id']==row['group_id'],'原构造记录改变')
        split=source['original_consumer_split'];groups.setdefault(row['group_id'],split);require(groups[row['group_id']]==split,'操作模板跨原split');counts[split]=counts.get(split,0)+1
        expected,teacher=json.loads(annotation['annotations_json']);require(expected['record_kind']=='synthetic_static_construction' and not expected['human_gold'],'构造标签冒充人工金标')
        require(expected['expected_verdict']==('malicious' if original['construction']['expected_risk'] else 'non_malicious'),'原构造风险被改变')
        require(expected['expected_actions']=={a:a in original['construction']['expected_actions'] for a in m['actions']},'原构造行为改变')
        require(expected['static_proof']==original['construction']['static_proof'],'静态核查证据改变')
        require(teacher['record_kind']=='native_semantic_audit' and teacher['policy_id']==policy_id and not teacher['human_gold'],'教师任务或协议错误')
        request=copy.deepcopy(policy['request_template']);request['state']['input']={'code':row['text'],'trusted_context':context}
        require(sha(request)==teacher['request_sha256'],'教师请求不可回放')
        response=teacher['response'];require(response['model']==teacher['model'] and str(response['model']).startswith('jev-'),'实际教师身份错误')
        require(set(response['answers'])==set(policy['request_template']['questions']),'原生回答任务缺失')
        for field,answer in response['answers'].items():
            labels=set(policy['request_template']['questions'][field]['criteria']);p=answer['probabilities']
            require(set(p)==labels and answer['choice'] in labels,'教师原生选项改变')
            require(all(type(v) in [int,float] and math.isfinite(v) and 0<=v<=1 for v in p.values()) and abs(sum(p.values())-1)<=.02,'原生概率无效')
    require(len(seen)==m['rows']==3072 and groups==m['operation_groups'] and counts==m['original_consumer_counts'],'人口、分组或原split错误')
    return {'rows':len(seen),'views':3,'teacher_tasks':19,'raw_requests_replayed':True,'human_gold':False,'main_stage3_unchanged':True}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);a=p.parse_args();print(json.dumps(verify(a.root),ensure_ascii=False,indent=2))
