#!/usr/bin/env python3
"""验证根目录和独立Stage目录的标准HF加载；不读取历史数据。"""
import argparse,gzip,json
from itertools import zip_longest
from pathlib import Path
from datasets import Features,get_dataset_config_names,load_dataset

def rows(base,info):
    for part in info['files']:
        with gzip.open(base/part['path'],'rt') as f:
            for line in f:yield json.loads(line)

def check_child(root,collection,report,cache):
    base=root/'stage3/reference'/collection
    if not base.exists():raise FileNotFoundError(base)
    m=json.loads((base/'manifest.json').read_text())
    views=[('data','samples'),('annotations','annotations'),('provenance','provenance')]
    if collection=='command_samples':views.append(('source_records','source_records'))
    assert set(get_dataset_config_names(str(base)))=={name for _,name in views}
    for view,name in views:
        info=m['views'][view];loaded=load_dataset(str(base),name=name,streaming=True,cache_dir=cache)['unsplit'];n=0
        originals=rows(base,info) if 'files' in info else (json.loads(line) for line in gzip.open(base/info['path'],'rt'))
        root_data=None
        if collection=='command_samples':root_data=iter(load_dataset(str(root),name='stage3_reference_commands'+('' if view=='data' else '_'+view),streaming=True,cache_dir=cache)['unsplit'])
        for original,value in zip_longest(originals,loaded):
            assert original is not None and value is not None and original==value,(collection,view,n)
            if root_data is not None:assert next(root_data)==original
            n+=1
        if root_data is not None:assert next(root_data,None) is None
        assert n==info['rows'];report['all_rows_equal'][collection+'/'+name]=n
        print(f'{collection}/{name}：{n}条逐行一致',flush=True)

def check_references(root,report,cache):
    for stage in ['stage2','stage3']:
        base=root/stage/'reference';m=json.loads((base/'manifest.json').read_text());split='validation' if stage=='stage2' else 'unsplit'
        for folder,info in m['views'].items():
            config=stage+'_reference'+('' if folder=='data' else '_'+folder);local_name='samples' if folder=='data' else folder
            data=load_dataset(str(root),name=config,streaming=True,cache_dir=cache)[split];local=load_dataset(str(base),name=local_name,streaming=True,cache_dir=cache)[split];n=0
            for original,a,b in zip_longest(rows(base,info),data,local):
                assert original is not None and original==a==b,(config,n)
                n+=1
            assert n==info['rows'];report['all_rows_equal'][config]=n;print(f'{config}：{n}条逐行一致',flush=True)
    for collection in ['semantic_contrasts','coverage_supplement','command_samples']:
        if (root/'stage3/reference'/collection).exists():check_child(root,collection,report,cache)

def check(root,references_only=False,supplement_only=None):
    root=Path(root).resolve();cache=str(root/'.cache/hf-check')
    expected={'stage2','stage2_syntax','stage3','stage3_annotations','stage3_provenance'}
    expected.update({'stage2_reference','stage3_reference','stage3_reference_annotations','stage3_reference_provenance','stage3_reference_reservations','stage3_reference_engineering','stage3_reference_bash_protocol_splits','stage3_reference_bash_workload'})
    expected.update({'stage3_reference_commands'+suffix for suffix in ('','_annotations','_provenance','_source_records')})
    names=get_dataset_config_names(str(root));assert set(names)==expected,names
    report={'configs':names,'all_rows_equal':{},'syntax_shards_first_row_equal':0,'default':'stage3'}
    if supplement_only:
        check_child(root,supplement_only,report,cache)
        default=next(iter(load_dataset(str(root),streaming=True,cache_dir=cache)['unsplit']));assert set(default)=={'id','text','context','group_id'}
        report['scope']='independent_supplement_and_default_boundary';return report
    if references_only:
        check_references(root,report,cache)
        default=next(iter(load_dataset(str(root),streaming=True,cache_dir=cache)['unsplit']));assert set(default)=={'id','text','context','group_id'}
        report['scope']='reference_views_and_default_config';return report
    m=json.loads((root/'stage2/manifest.json').read_text());data=load_dataset(str(root),name='stage2',streaming=True,cache_dir=cache);local=load_dataset(str(root/'stage2'),name='corpus',streaming=True,cache_dir=cache)
    for split,info in m['splits'].items():
        n=0
        for original,a,b in zip_longest(rows(root/'stage2',info),data[split],local[split]):
            assert original is not None and original==a==b,('stage2',split,n)
            n+=1
        assert n==info['rows'];report['all_rows_equal']['stage2/'+split]=n;print(f'Stage2 {split}：{n}条逐行一致',flush=True)
    features=Features.from_dict(json.loads((root/'stage2/features.json').read_text())['annotations'])
    syntax=load_dataset(str(root),name='stage2_syntax',streaming=True,cache_dir=cache);local_syntax=load_dataset(str(root/'stage2'),name='syntax',streaming=True,cache_dir=cache)
    for split,info in m['annotations'].items():
        first=next(rows(root/'stage2',info));assert next(iter(syntax[split]))==next(iter(local_syntax[split]))==first
        for part in info['files']:
            path=root/'stage2'/part['path']
            with gzip.open(path,'rt') as f:original=json.loads(next(f))
            loaded=next(iter(load_dataset('json',data_files=str(path),features=features,streaming=True,chunksize=1024**2,cache_dir=cache)['train']))
            assert original==loaded,path
            report['syntax_shards_first_row_equal']+=1
    m=json.loads((root/'stage3/manifest.json').read_text());first_data=None
    for folder,config,local_name in [('data','stage3','samples'),('annotations','stage3_annotations','annotations'),('provenance','stage3_provenance','provenance')]:
        data=load_dataset(str(root),name=config,streaming=True,cache_dir=cache)['unsplit'];local=load_dataset(str(root/'stage3'),name=local_name,streaming=True,cache_dir=cache)['unsplit'];n=0
        for original,a,b in zip_longest(rows(root/'stage3',m[folder]),data,local):
            assert original is not None and original==a==b,(config,n)
            if folder=='data' and first_data is None:first_data=original
            n+=1
        assert n==m[folder]['rows'];report['all_rows_equal'][config]=n;print(f'{config}：{n}条逐行一致',flush=True)
    assert next(iter(load_dataset(str(root),streaming=True,cache_dir=cache)['unsplit']))==first_data
    assert set(first_data)=={'id','text','context','group_id'}
    check_references(root,report,cache)
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--report',type=Path);p.add_argument('--references-only',action='store_true',help='只逐行复核参考配置及默认配置边界');p.add_argument('--supplement-only',choices=['semantic_contrasts','coverage_supplement','command_samples'],help='仅复核指定独立补充集及默认主池边界');a=p.parse_args();r=check(a.root,a.references_only,a.supplement_only)
    if a.report:a.report.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(r,ensure_ascii=False,indent=2))
