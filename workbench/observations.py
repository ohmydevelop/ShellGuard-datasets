"""私有本机来源HF包的可重建只读投影；不向人工账本写样本或标签。"""
import gzip,hashlib,json,sqlite3
from pathlib import Path
from .index import canonical,connect,schema,put_sample,packed,input_sha

def ensure(path):
    path=Path(path)
    if path.exists():return
    path.parent.mkdir(parents=True,exist_ok=True)
    with connect(path) as c:
        schema(c);c.execute("INSERT INTO meta VALUES('source_summary','{}')")

def rows(base,manifest,view):
    info=manifest['views'][view];path=(base/info['path']).resolve()
    if not path.is_relative_to(base.resolve()) or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=info['sha256']:raise ValueError('本机观察视图身份不匹配')
    with gzip.open(path,'rt') as f:values=list(map(json.loads,f))
    if len(values)!=info['rows']:raise ValueError('本机观察行数不匹配')
    return values

def build(root,base,predictions=None,old_predictions=None):
    root=Path(root);base=Path(base);manifest=json.loads((base/'manifest.json').read_text());identity=manifest['identity']
    if hashlib.sha256(canonical({k:v for k,v in manifest.items() if k!='identity'}).encode()).hexdigest()!=identity:raise ValueError('本机观察清单身份不匹配')
    if manifest.get('private_local_only') is not True or manifest.get('human_gold') is not False:raise ValueError('本机来源用途不正确')
    samples=rows(base,manifest,'samples');provenance={r['id']:json.loads(r['source_json']) for r in rows(base,manifest,'provenance')};events=rows(base,manifest,'events')
    if set(provenance)!={r['id'] for r in samples}:raise ValueError('本机观察来源未对齐')
    event_map={}
    for event in events:event_map.setdefault(event['sample_id'],[]).append(event)
    references={}
    def add(sid,value):
        order=value.get('verdict_order',[]);probabilities=value.get('verdict_probabilities',[]);task='binary_risk' if order==['non_malicious','malicious'] else 'verdict' if order==['benign','suspicious','malicious'] else None
        if task is None or len(probabilities)!=len(order):raise ValueError('本机模型参考类别顺序不支持')
        record={'annotation_id':'local-model-'+hashlib.sha256(canonical([sid,value['model_id'],value]).encode()).hexdigest(),'model':value['model_id'],'record_kind':'local_model_reference','status':'available','human_gold':False,
                'response':{'model':value['model_id'],'answers':{task:{'choice':value['verdict'],'probabilities':dict(zip(order,probabilities))}}},'raw_model_output':value,'evidence_sufficiency_available':False}
        references.setdefault(sid,{}).setdefault(value['model_id'],record)
    if predictions:
        with Path(predictions).open() as f:
            for line in f:
                r=json.loads(line)
                if r['status']=='predicted':add(r['sample_id'],r['model_output'])
    if old_predictions:
        with Path(old_predictions).open() as f:
            for line in f:
                r=json.loads(line);sid='local-'+input_sha(r['input']['text'],r['input']['context'])
                if sid in provenance:add(sid,r['output'])
    destination=root/'workbench/.local/observations.sqlite';destination.parent.mkdir(parents=True,exist_ok=True);temp=destination.with_name('.observations.building.sqlite')
    if temp.exists():raise ValueError('已有未完成本机观察投影，请检查后恢复')
    c=connect(temp);temp.chmod(0o600);schema(c);visible=0
    try:
        for row in samples:
            facts=provenance[row['id']]
            if not facts['review_visible'] or facts['sensitivity_flags'] or facts['protected_input_overlap']:continue
            context=json.loads(row['context_json']);item={**row,'context':context}
            if input_sha(row['text'],context)!=facts['input_sha256']:raise ValueError('本机输入身份不匹配')
            pk=put_sample(c,'local',item,source='本机观察');visible+=1
            source={'source':'本机只读观察','facts':facts,'events':event_map.get(row['id'],[]),'source_manifest_identity':identity,'warning':'未人工确认；历史行与sudo日志不保证原Shell边界，来源事实不等于合法授权；历史暴露项不是新盲测。'}
            c.execute('INSERT INTO payloads VALUES(?,?,?)',(pk,'source',packed(source)))
            for reference in references.get(row['id'],{}).values():c.execute('INSERT INTO teachers VALUES(?,?,?,?,?,?)',(pk,reference['annotation_id'],reference['model'],reference['record_kind'],None,packed(reference)))
        c.execute("INSERT INTO search(search) VALUES('rebuild')")
        summary={k:v for k,v in manifest.items() if k not in ['views','sources']};summary.update(indexed_visible_rows=visible,predictions_are_gold=False,automatic_gold_created=0)
        c.execute("INSERT INTO meta VALUES('source_summary',?)",(canonical(summary),));c.commit();c.execute('PRAGMA journal_mode=DELETE');c.close()
        temp.chmod(0o600);temp.replace(destination)
    except BaseException:
        c.close();raise
    return summary

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--base',type=Path,required=True);p.add_argument('--predictions',type=Path);p.add_argument('--old-predictions',type=Path);a=p.parse_args()
    print(canonical(build(a.root,a.base,a.predictions,a.old_predictions)))
