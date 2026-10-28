#!/usr/bin/env python3
"""独立校验最终Stage2/Stage3；不依赖历史版本、网关、模型或Tokenizer。"""
import argparse,gzip,hashlib,importlib.util,json,sys
from itertools import zip_longest
from pathlib import Path
_spec=importlib.util.spec_from_file_location('shellguard_stage3',Path(__file__).with_name('verify_stage3.py'))
verify_stage3=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(verify_stage3)
FORBIDDEN={'input_ids','attention_mask','special_tokens_mask','token_type_ids','position_ids','token_length','code_tokens','context_tokens','fits_model','model_reference','tokenizer','tokenizer_identity','verdict_label','verdict_mask','action_labels','action_mask','type_id','field_id','role_id','parent_type_id'}
FLAGS={'named','extra','missing','error','has_error','role_known','structure_known'}
def require(condition,message):
 if not condition:raise ValueError(message)
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(v):return hashlib.sha256(v.encode() if isinstance(v,str) else v).hexdigest()
def sha_file(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(8*1024**2),b''):h.update(block)
 return h.hexdigest()
def safe_path(root,relative):
 p=Path(relative);require(not p.is_absolute() and '..' not in p.parts,'清单路径越界')
 path=root/p;require(path.resolve().is_relative_to(root.resolve()) and path.is_file() and not path.is_symlink(),'文件缺失或非独立普通文件：'+relative)
 return path
def reject_model_fields(value):
 if isinstance(value,dict):
  require(not FORBIDDEN.intersection(value),'出现模型编码或训练缓存字段')
  for v in value.values():reject_model_fields(v)
 elif isinstance(value,list):
  for v in value:reject_model_fields(v)
def payloads(root,info):
 require(info['rows']==sum(f['rows'] for f in info['files']),'清单行数不符')
 for f in info['files']:
  p=safe_path(root,f['path']);require(p.stat().st_size==f['bytes'] and sha_file(p)==f['sha256'],'文件SHA或大小不符：'+f['path'])
def metadata(root,manifest):
 for item in manifest['metadata_files']:
  path=safe_path(root,item['path'])
  require(path.stat().st_size==item['bytes'] and sha_file(path)==item['sha256'],'元数据SHA或大小不符：'+item['path'])
def records(root,info):
 total=0;whole=hashlib.sha256()
 for f in info['files']:
  p=safe_path(root,f['path']);part=hashlib.sha256();n=0
  with gzip.open(p,'rb') as handle:
   for line in handle:
    require(line.endswith(b'\n') and line.strip(),'JSONL行不完整')
    part.update(line);whole.update(line);n+=1;total+=1
    row=json.loads(line);require(isinstance(row,dict),'样本必须是JSON对象');reject_model_fields(row);yield row
  require(n==f['rows'] and part.hexdigest()==f['uncompressed_sha256'],'分片解压身份不符')
 require(total==info['rows'] and whole.hexdigest()==info['content_sha256'],'完整视图解压身份不符')
def core_identity(row,fields,seen):
 require(set(row)==set(fields),'主样本字段不符合精简schema')
 require(isinstance(row['id'],str) and row['id'] and row['id'] not in seen,'样本ID缺失或重复');seen.add(row['id'])
 require(isinstance(row['text'],str) and isinstance(row['group_id'],str) and row['group_id'],'原文或分组格式不符')
def verify_stage2(root,deep):
 m=json.loads((root/'manifest.json').read_text());require(m['model_independent'] is True and m['schema']=='shellguard-text-v2','非通用Stage2格式')
 require(m['annotation_status']['training_ready'] is False and m['annotation_status']['human_reviewed_real_samples']==0,'不得晋升未验收语法注释')
 metadata(root,m);payloads(root,m['source_catalog'])
 summary={}
 for split,info in m['splits'].items():
  payloads(root,info);payloads(root,m['annotations'][split]);payloads(root,m['provenance'][split])
  require(info['rows']==m['annotations'][split]['rows']==m['provenance'][split]['rows'],'三视图人口不一致')
  if deep:
   seen=set()
   for row,annotation,provenance in zip_longest(records(root,info),records(root,m['annotations'][split]),records(root,m['provenance'][split])):
    require(row is not None and annotation is not None and provenance is not None,'视图连接不完整')
    core_identity(row,['id','text','group_id'],seen)
    require(row['id']==annotation['id']==provenance['id'],'语法/来源未按ID对应原文')
    reject_model_fields(json.loads(provenance['source_json']))
    require(set(annotation)=={'id','dialect','parse_status','eligible','text_eligible','ignore_reasons','nodes'},'注释字段不符')
    require(type(annotation['eligible']) is bool and type(annotation['text_eligible']) is bool,'资格必须明确')
    raw=row['text'].encode();length=len(raw);nodes=annotation['nodes']
    for i,node in enumerate(nodes):
     require(set(node)=={'type','span','parent','field','flags'} and isinstance(node['type'],str),'语法节点字段不符')
     a,b=node['span'];require(type(a) is int and type(b) is int and 0<=a<=b<=length,'字节跨度越界');raw[a:b].decode('utf-8')
     require(node['parent'] is None or (type(node['parent']) is int and 0<=node['parent']<i),'父节点索引不符')
     require(node['field'] is None or isinstance(node['field'],str),'字段名非字符串')
     require(set(node['flags'])<=FLAGS,'未知语法标志')
     if not annotation['eligible']:require(not {'role_known','structure_known'}.intersection(node['flags']),'不合格语法不能升级为有效目标')
   require(len(seen)==info['rows'],'Stage2人口不符')
  summary[split]={'records':info['rows'],'text_shards':len(info['files']),'annotations_optional':True,'rows_reparsed':deep}
  print('Stage2 '+split+'：通用格式校验通过',flush=True)
 return summary

def verify(root,deep_stage2=False):
    root=Path(root).resolve()
    result={'stage2':verify_stage2(root/'stage2',deep_stage2),'stage3':verify_stage3.verify(root/'stage3')}
    spec=importlib.util.spec_from_file_location('shellguard_reference',Path(__file__).with_name('verify_reference.py'));module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);result['reference']=module.verify(root)
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--deep-stage2',action='store_true',help='逐行复核全部Stage2语法字节跨度和三视图连接')
    args=p.parse_args()
    try:print(json.dumps(verify(args.root,args.deep_stage2),ensure_ascii=False,indent=2))
    except (OSError,ValueError,KeyError,TypeError,StopIteration) as e:print('校验失败：'+str(e),file=sys.stderr);sys.exit(1)
