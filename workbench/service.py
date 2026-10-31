"""服务端分页、真实统计与详情；人工投影与原始语料分离。"""
import json,re,sqlite3
from pathlib import Path
from .index import Connection,canonical,connect,unpack
from .store import ValidationError
from .gold_schema import card,features
from .observations import ensure

SOURCE_NAMES={'stage3':'原始主池','stage3/experimental/expert-rules-v1':'专家试验','stage3/experimental/expert-rules-v2':'专家扩样','stage2':'Shell语料','人工构建':'人工构建','本机观察':'本机观察'}

class Service:
    def __init__(self,root,index,gold):
        self.root=Path(root);self.index=Path(index);self.gold=gold;self.observations=self.root/'workbench/.local/observations.sqlite';ensure(self.observations)
    def connection(self):
        self.gold.sync();c=sqlite3.connect(f'file:{self.index}?mode=ro',uri=True,timeout=30,factory=Connection);c.row_factory=sqlite3.Row;c.execute('ATTACH DATABASE ? AS human',(str(self.gold.db),));c.execute('ATTACH DATABASE ? AS observed',(str(self.observations),))
        c.execute('CREATE TEMP VIEW all_samples AS SELECT * FROM main.samples UNION ALL SELECT -pk,stage,id,split,group_id,text,context,input_sha,source,chars,machine_choice,ambiguity,disagreement,abstained FROM human.samples UNION ALL SELECT -1000000000-pk,stage,id,split,group_id,text,context,input_sha,source,chars,machine_choice,ambiguity,disagreement,abstained FROM observed.samples')
        c.execute('PRAGMA query_only=ON');return c
    def stats(self):
        with self.connection() as c:
            summary=json.loads(c.execute("SELECT value FROM main.meta WHERE key='summary'").fetchone()[0]);reviews=dict(c.execute("SELECT r.status,count(*) FROM human.reviews r JOIN all_samples s ON s.stage=r.stage AND s.id=r.id AND s.input_sha=r.input_sha GROUP BY r.status"));manual=c.execute('SELECT count(*) FROM human.samples').fetchone()[0]
            coverage=json.loads((self.root/'stage3/manifest.json').read_text())['counts'];summary['coverage']={'complete':coverage['full_jev_classification_available'],'total':coverage['samples'],'ratio':coverage['full_jev_classification_available']/coverage['samples']};summary['counts']['manual']=manual;summary['reviews']={k:reviews.get(k,0) for k in ['draft','review','gold']};summary['gold_by_stage']=dict(c.execute("SELECT r.stage,count(*) FROM human.reviews r JOIN all_samples s ON s.stage=r.stage AND s.id=r.id AND s.input_sha=r.input_sha WHERE r.status='gold' GROUP BY r.stage"));summary['source_names']=SOURCE_NAMES
            tasks=c.execute("SELECT count(r.verdict),count(r.binary_risk),count(r.evidence_sufficient),coalesce(sum(r.evidence_sufficient=0),0) FROM human.reviews r JOIN all_samples s ON s.stage=r.stage AND s.id=r.id AND s.input_sha=r.input_sha WHERE r.status='gold'").fetchone()
            summary['gold_by_task']=dict(zip(['verdict','binary_risk','evidence_sufficient','evidence_insufficient'],tasks))
            summary['counts']['local']=c.execute('SELECT count(*) FROM observed.samples').fetchone()[0]
            summary['local_observations']=json.loads(c.execute("SELECT value FROM observed.meta WHERE key='source_summary'").fetchone()[0])
            return summary
    def list(self,params):
        stage=params.get('stage','stage3');status=params.get('status','all');choice=params.get('choice','all');priority=params.get('priority','all');order=params.get('sort','default');query=params.get('q','').strip();split=params.get('split','all')
        if stage not in {'stage2','stage3','manual','local'} or status not in {'all','pending','draft','review','gold'} or choice not in {'all','benign','suspicious','malicious','unknown','unreported','mixed'} or priority not in {'all','disagreement','abstained'} or order not in {'default','uncertain','longest','shortest'} or split not in {'all','train','validation','test','unsplit'} or len(query)>256:raise ValidationError('筛选参数不正确')
        try:page=max(1,min(int(params.get('page',1)),100000));limit=max(1,min(int(params.get('limit',40)),100))
        except (ValueError,TypeError):raise ValidationError('分页参数不正确')
        table='human.samples' if stage=='manual' else 'observed.samples' if stage=='local' else 'main.samples';where=['s.stage=?'];values=[stage]
        if status!='all':
            matching='SELECT r.id FROM human.reviews r JOIN '+table+' original ON original.stage=r.stage AND original.id=r.id AND original.input_sha=r.input_sha WHERE r.stage=?'
            if status!='pending':matching+=' AND r.status=?'
            where.append('s.id '+('NOT IN' if status=='pending' else 'IN')+' ('+matching+')');values.append(stage)
            if status!='pending':values.append(status)
        if choice!='all':where.append('s.machine_choice=?');values.append(choice)
        if priority!='all':where.append('s.'+('disagreement' if priority=='disagreement' else 'abstained')+'=1')
        if split!='all':where.append('s.split=?');values.append(split)
        if query:
            if re.fullmatch(r'(?:(?:manual|local)-)?[0-9a-fA-F]{6,64}',query):
                prefix=query.lower();where.append('s.id>=? AND s.id<?');values.extend([prefix,prefix+'\uffff'])
            else:
                words=re.findall(r'\w+',query,flags=re.UNICODE)
                if not words:raise ValidationError('请输入命令关键词（例如curl）或样本ID。')
                if stage in ['manual','local']:where.append('s.text LIKE ?');values.append('%'+query+'%')
                else:
                    expr=' AND '.join('"'+w.replace('"','""')+'"*' for w in words[:12]);where.append('s.pk IN (SELECT rowid FROM main.search WHERE search MATCH ?)');values.append(expr)
        condition=' AND '.join(where);sorting={'default':'s.pk ASC','uncertain':'s.disagreement DESC,s.ambiguity DESC,s.pk','longest':'s.chars DESC,s.pk','shortest':'s.chars ASC,s.pk'}[order]
        with self.connection() as c:
            total=c.execute('SELECT count(*) FROM '+table+' s WHERE '+condition,values).fetchone()[0];page=min(page,max(1,(total+limit-1)//limit))
            sql='WITH page AS MATERIALIZED (SELECT s.pk AS row_order,s.ambiguity,s.stage,s.id,s.split,s.group_id,s.input_sha,substr(s.text,1,160) AS preview,s.chars,s.source,s.machine_choice,s.disagreement,s.abstained FROM '+table+' s WHERE '+condition+' ORDER BY '+sorting+' LIMIT ? OFFSET ?) SELECT p.stage,p.id,p.split,p.group_id,p.preview,p.chars,p.source,p.machine_choice,p.disagreement,p.abstained,r.status,r.verdict AS human_verdict,r.revision FROM page p LEFT JOIN human.reviews r ON r.stage=p.stage AND r.id=p.id AND r.input_sha=p.input_sha ORDER BY '+sorting.replace('s.pk','p.row_order').replace('s.','p.')
            records=c.execute(sql,values+[limit,(page-1)*limit]).fetchall()
            return {'rows':[dict(r) for r in records],'total':total,'page':page,'limit':limit,'pages':max(1,(total+limit-1)//limit)}
    def sample(self,stage,sid):
        with self.connection() as c:
            row=c.execute('SELECT * FROM all_samples WHERE stage=? AND id=?',(stage,sid)).fetchone()
            if not row:raise KeyError('样本不存在')
            result=dict(row);result['context']=json.loads(result['context']);r=c.execute('SELECT * FROM human.reviews WHERE stage=? AND id=? AND input_sha=?',(stage,sid,result['input_sha'])).fetchone();result['review']=dict(r) if r else None
            if r:
                result['review']['actions']=json.loads(r['actions'])
                result['review']['evidence_sufficient']=bool(r['evidence_sufficient']) if r['evidence_sufficient'] is not None else None
            return result
    def evidence(self,stage,sid,kind):
        sample=self.sample(stage,sid)
        if stage=='manual':return {'kind':kind,'data':[] if kind=='teachers' else {'source':'人工构建','input_sha256':sample['input_sha']}}
        pk=-1000000000-sample['pk'] if stage=='local' else sample['pk']
        with connect(self.observations if stage=='local' else self.index) as c:
            if kind=='teachers':return {'kind':kind,'data':[unpack(r['raw']) for r in c.execute('SELECT raw FROM teachers WHERE sample_pk=? ORDER BY rowid',(pk,))]}
            if kind not in {'source','syntax'}:raise ValidationError('未知证据类型')
            row=c.execute('SELECT raw FROM payloads WHERE sample_pk=? AND kind=?',(pk,kind)).fetchone()
            return {'kind':kind,'data':unpack(row['raw']) if row else None}
    def export(self):
        with self.connection() as c:
            rows=c.execute("SELECT s.*,r.verdict,r.binary_risk,r.evidence_sufficient,r.actions,r.rationale,r.reviewer,r.reference_seen,r.updated_at,r.revision FROM all_samples s JOIN human.reviews r ON r.stage=s.stage AND r.id=s.id AND r.input_sha=s.input_sha WHERE r.status='gold' ORDER BY s.stage,s.id").fetchall()
        if not rows:raise ValidationError('还没有已确认的人工金标。请先完成风险选择、判断理由和署名。')
        result=[]
        for r in rows:
            actions=json.loads(r['actions']);labels={'verdict':r['verdict'],'binary_risk':r['binary_risk'],'evidence_sufficient':bool(r['evidence_sufficient']) if r['evidence_sufficient'] is not None else None,'actions':actions}
            result.append({'id':r['id'],'stage':r['stage'],'source_split':r['split'],'text':r['text'],'context':json.loads(r['context']),'group_id':r['group_id'],'input_sha256':r['input_sha'],'labels':labels,'gold_fields':[k for k in ['verdict','binary_risk','evidence_sufficient'] if labels[k] is not None]+['actions.'+a for a,v in actions.items() if v is not None],'reviewer':r['reviewer'],'rationale':r['rationale'],'reviewed_at':r['updated_at'],'revision':r['revision'],'model_reference_viewed':bool(r['reference_seen'])})
        raw=(''.join(canonical(r)+'\n' for r in result)).encode();directory=self.gold.directory/'data';directory.mkdir(exist_ok=True)
        import os,tempfile
        fd,temp=tempfile.mkstemp(prefix='.export-',dir=directory)
        try:
            with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
            os.replace(temp,directory/'annotations.jsonl')
        finally:
            if os.path.exists(temp):os.unlink(temp)
        metadata=card(self.root,self.gold.actions);readme=self.gold.directory/'README.md';body=readme.read_text() if readme.exists() else '# 人工金标\n\n本数据仅包含用户明确确认的人工判断。\n'
        if body.startswith('---\n'):body=body.split('---',2)[2].lstrip()
        text='---\n'+json.dumps(metadata,ensure_ascii=False,indent=2)+'\n---\n'+body
        if not readme.exists() or readme.read_text()!=text:readme.write_text(text)
        (self.gold.directory/'features.json').write_text(json.dumps({'data':features(self.root,self.gold.actions)},ensure_ascii=False,indent=2)+'\n')
        return raw
