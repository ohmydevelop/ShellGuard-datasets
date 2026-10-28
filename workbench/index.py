"""只读语料的SQLite查询投影；可从原数据重建。"""
import collections,gzip,hashlib,json,math,re,sqlite3,time,zlib
from pathlib import Path

CLASSIFICATIONS={'native_classification','stored_classification','native_completion'}
RISK={'benign','suspicious','malicious','unknown'}

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)

def input_sha(text,context):
    return hashlib.sha256(canonical({'text':text,'context':context}).encode()).hexdigest()

class Connection(sqlite3.Connection):
    def __exit__(self,*args):
        try:return super().__exit__(*args)
        finally:self.close()

def normalize_context(value):
    if value is None:return None
    if not isinstance(value,dict) or set(value)-{'authorization','process'}:raise ValueError('可信上下文仅支持authorization和process对象，其他说明请写入判断理由。')
    result={'authorization':None,'process':None}
    definitions={'authorization':{'operations':[],'resource_scope':None,'state':None},'process':{'executable':None,'parent_executable':None,'parent_cmdline':None,'network_application_ancestor':None}}
    for kind,fields in definitions.items():
        item=value.get(kind)
        if item is None:continue
        if not isinstance(item,dict) or set(item)-set(fields):raise ValueError(kind+'上下文字段不正确')
        normalized={**fields,**item}
        for key,v in normalized.items():
            if key=='operations':
                if not isinstance(v,list) or not all(isinstance(x,str) for x in v):raise ValueError('operations必须是字符串数组')
                normalized[key]=sorted(set(v))
            elif key=='network_application_ancestor':
                if v is not None and type(v) is not bool:raise ValueError('进程祖先标记必须为true/false/null')
            elif v is not None and not isinstance(v,str):raise ValueError('上下文字段必须为字符串或null')
        result[kind]=normalized
    return result if any(v is not None for v in result.values()) else None

def connect(path):
    c=sqlite3.connect(path,timeout=30,factory=Connection);c.row_factory=sqlite3.Row
    c.execute('PRAGMA busy_timeout=30000');c.execute('PRAGMA foreign_keys=ON')
    return c

def packed(value):
    return zlib.compress((value if isinstance(value,str) else canonical(value)).encode(),1)

def unpack(value):
    return json.loads(zlib.decompress(value)) if value else None

def source_rows(base,info):
    whole=hashlib.sha256();total=0
    for item in info['files']:
        path=base/item['path'];digest=hashlib.sha256();n=0
        with path.open('rb') as raw:
            checksum=hashlib.file_digest(raw,'sha256').hexdigest()
        if path.stat().st_size!=item['bytes'] or checksum!=item['sha256']:raise ValueError('分片身份改变：'+str(path))
        with gzip.open(path,'rb') as f:
            for line in f:
                digest.update(line);whole.update(line);n+=1;total+=1;yield line
        if n!=item['rows'] or digest.hexdigest()!=item['uncompressed_sha256']:raise ValueError('分片内容改变：'+str(path))
    if total!=info['rows'] or whole.hexdigest()!=info['content_sha256']:raise ValueError('视图身份改变')

def fingerprint(root):
    return hashlib.sha256(b'shellguard-workbench-index-1'+b''.join((root/s/'manifest.json').read_bytes() for s in ['stage2','stage3'])).hexdigest()

def schema(c):
    c.executescript('''
    PRAGMA journal_mode=WAL;
    CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE samples(pk INTEGER PRIMARY KEY,stage TEXT,id TEXT,split TEXT,group_id TEXT,text TEXT,context TEXT,input_sha TEXT,source TEXT,chars INTEGER,machine_choice TEXT,ambiguity REAL DEFAULT 0,disagreement INTEGER DEFAULT 0,abstained INTEGER DEFAULT 0,UNIQUE(stage,id));
    CREATE INDEX samples_stage ON samples(stage,pk);
    CREATE INDEX samples_group ON samples(stage,group_id);
    CREATE INDEX samples_choice ON samples(stage,machine_choice,pk);
    CREATE INDEX samples_priority ON samples(stage,disagreement DESC,ambiguity DESC,pk);
    CREATE INDEX samples_split ON samples(stage,split,pk);
    CREATE VIRTUAL TABLE search USING fts5(text,content='samples',content_rowid='pk',tokenize='unicode61');
    CREATE TABLE teachers(sample_pk INTEGER,annotation_id TEXT,model TEXT,kind TEXT,choice TEXT,raw BLOB,PRIMARY KEY(sample_pk,annotation_id));
    CREATE TABLE payloads(sample_pk INTEGER,kind TEXT,raw BLOB,PRIMARY KEY(sample_pk,kind));
    ''')

def put_sample(c,stage,row,split='unsplit',source=None):
    context=row.get('context');identity=input_sha(row['text'],context)
    cur=c.execute('INSERT INTO samples(stage,id,split,group_id,text,context,input_sha,source,chars) VALUES(?,?,?,?,?,?,?,?,?)',(stage,row['id'],split,row['group_id'],row['text'],canonical(context),identity,source or stage,len(row['text'])))
    return cur.lastrowid

def record_choice(answer):
    if not isinstance(answer,dict):return None
    value=answer.get('choice',answer.get('value'))
    return value if value in RISK else None

def build(root,path):
    root=Path(root).resolve();path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    stamp=fingerprint(root)
    if path.exists():
        with connect(path) as existing:
            row=existing.execute("SELECT value FROM meta WHERE key='fingerprint'").fetchone()
            if row and json.loads(row[0])==stamp:
                existing.execute('CREATE INDEX IF NOT EXISTS samples_input ON samples(input_sha)');existing.execute('CREATE INDEX IF NOT EXISTS samples_longest ON samples(stage,chars DESC,pk)');existing.execute('CREATE INDEX IF NOT EXISTS samples_shortest ON samples(stage,chars,pk)');return
        raise ValueError('语料身份发生变化，请停止服务后使用index --rebuild重建查询索引；gold事件账本须保留。')
    temp=path.with_suffix('.building');temp.unlink(missing_ok=True);c=connect(temp);schema(c);ids={};started=time.monotonic()
    actions=json.loads((root/'stage3/taxonomy.json').read_text())['actions'];risk=collections.Counter();action_counts={a:collections.Counter() for a in actions};protocols={};record_total=0
    try:
        for stage in ['stage3','stage2']:
            base=root/stage;m=json.loads((base/'manifest.json').read_text());splits=m['splits'] if stage=='stage2' else {'unsplit':m['data']}
            for split,info in splits.items():
                for line in source_rows(base,info):
                    row=json.loads(line);pk=put_sample(c,stage,row,split);ids[(stage,row['id'])]=pk
                c.commit();print(f'索引原文：{stage}/{split} {info["rows"]:,}条',flush=True)
        base=root/'stage3';m=json.loads((base/'manifest.json').read_text())
        for line in source_rows(base,m['annotations']):
            row=json.loads(line);pk=ids[('stage3',row['id'])];sample=c.execute('SELECT input_sha FROM samples WHERE pk=?',(pk,)).fetchone();assert row['input_sha256']==sample['input_sha']
            choices=set();primary=set();entropies=[];abstained=False
            for record in json.loads(row['annotations_json']):
                response=record.get('response');answers=response.get('answers',{}) if isinstance(response,dict) else {};choice=record_choice(answers.get('verdict'))
                if choice and record['status']=='available':
                    if choice!='unknown':choices.add(choice)
                    else:abstained=True
                if record['record_kind'] in CLASSIFICATIONS and record['status']=='available' and str(record['model']).startswith('jev-'):
                    reported=choice or 'unreported';primary.add(reported);risk[reported]+=1;record_total+=1
                    key=canonical({'model':record['model'],'kind':record['record_kind'],'policy_id':(record.get('policy') or {}).get('id')});p=protocols.setdefault(key,collections.Counter());p[reported]+=1
                    probs=(answers.get('verdict') or {}).get('probabilities',{})
                    if probs and all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in probs.values()):entropies.append(-sum(v*math.log(v) for v in probs.values() if v>0)/math.log(len(probs)))
                    for name in actions:
                        a=answers.get(name) or {};v=a.get('choice',a.get('value'));state='yes' if v=='yes' or v is True or type(v) is int and v==1 else 'no' if v=='no' or v is False or type(v) is int and v==0 else 'unknown' if v=='unknown' else 'unreported';action_counts[name][state]+=1
                c.execute('INSERT INTO teachers VALUES(?,?,?,?,?,?)',(pk,record['annotation_id'],record['model'],record['record_kind'],choice,packed(record)))
            label=next(iter(primary)) if len(primary)==1 else 'mixed' if primary else None
            c.execute('UPDATE samples SET machine_choice=?,ambiguity=?,disagreement=?,abstained=? WHERE pk=?',(label,sum(entropies)/len(entropies) if entropies else 0,int(len(choices)>1),int(abstained),pk))
        c.commit();print('索引原始教师回答完成',flush=True)
        for stage in ['stage3','stage2']:
            base=root/stage;m=json.loads((base/'manifest.json').read_text());views=m['provenance'].values() if stage=='stage2' else [m['provenance']]
            for info in views:
                for line in source_rows(base,info):
                    row=json.loads(line);pk=ids[(stage,row['id'])];c.execute('INSERT INTO payloads VALUES(?,?,?)',(pk,'source',packed(row['source_json'])))
                    if stage=='stage3':
                        d=json.loads(row['source_json']);source=d['source']['dataset'];c.execute('UPDATE samples SET source=? WHERE pk=?',(source,pk))
                c.commit()
            print(f'索引来源：{stage}完成',flush=True)
        m=json.loads((root/'stage2/manifest.json').read_text())
        for split,info in m['annotations'].items():
            n=0
            for line in source_rows(root/'stage2',info):
                match=re.search(rb'"id"\s*:\s*"([^"\\]+)"',line)
                if not match:raise ValueError('语法事实缺少稳定ID')
                pk=ids[('stage2',match[1].decode())];c.execute('INSERT INTO payloads VALUES(?,?,?)',(pk,'syntax',zlib.compress(line,1)));n+=1
                if n%5000==0:c.commit()
            c.commit();print(f'索引语法：{split} {n:,}条',flush=True)
        c.execute("INSERT INTO search(search) VALUES('rebuild')");c.commit()
        summary={'risk':dict(risk),'risk_records':record_total,'protocols':[{'protocol':json.loads(k),'counts':dict(v)} for k,v in protocols.items()],'actions':{k:dict(v) for k,v in action_counts.items()},'counts':dict(c.execute('SELECT stage,count(*) FROM samples GROUP BY stage')),'splits':[dict(r) for r in c.execute('SELECT stage,split,count(*) AS count FROM samples GROUP BY stage,split')],'sources':[dict(r) for r in c.execute('SELECT stage,source,count(*) AS count FROM samples GROUP BY stage,source')],'groups':dict(c.execute('SELECT stage,count(DISTINCT group_id) FROM samples GROUP BY stage')),'lengths':{},'priority':dict(c.execute('SELECT name,value FROM (SELECT \'disagreement\' name,count(*) value FROM samples WHERE stage=\'stage3\' AND disagreement=1 UNION ALL SELECT \'abstained\',count(*) FROM samples WHERE stage=\'stage3\' AND abstained=1)'))}
        for stage in ['stage2','stage3']:
            summary['lengths'][stage]=[{'label':label,'count':c.execute('SELECT count(*) FROM samples WHERE stage=? AND chars>=? AND chars<?',(stage,lo,hi)).fetchone()[0]} for label,lo,hi in [('≤80',0,81),('81–160',81,161),('161–320',161,321),('321–640',321,641),('641–1280',641,1281),('>1280',1281,10**12)]]
        for key,value in [('fingerprint',stamp),('summary',summary)]:c.execute('INSERT INTO meta VALUES(?,?)',(key,canonical(value)))
        c.commit();c.execute('PRAGMA wal_checkpoint(TRUNCATE)');c.close();temp.rename(path);print(f'索引就绪，用时{time.monotonic()-started:.1f}秒：{path}',flush=True)
    except BaseException:
        c.close();raise
