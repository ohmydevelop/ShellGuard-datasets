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

def check(root):
    root=Path(root).resolve();cache=str(root/'.cache/hf-check')
    expected={'stage2','stage2_syntax','stage3','stage3_annotations','stage3_provenance'}
    names=get_dataset_config_names(str(root));assert set(names)==expected,names
    report={'configs':names,'all_rows_equal':{},'syntax_shards_first_row_equal':0,'default':'stage3'}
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
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--report',type=Path);a=p.parse_args();r=check(a.root)
    if a.report:a.report.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(r,ensure_ascii=False,indent=2))
