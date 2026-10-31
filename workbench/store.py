"""追加式人工事件账本及可重建SQLite投影。"""
import contextlib,datetime,fcntl,hashlib,json,os,threading,uuid
from pathlib import Path
from .index import canonical,connect,input_sha,normalize_context

class ValidationError(ValueError):pass
class ConflictError(ValueError):pass

class GoldStore:
    def __init__(self,directory,actions):
        self.directory=Path(directory).resolve();self.directory.mkdir(parents=True,exist_ok=True)
        local=self.directory/'.local';local.mkdir(exist_ok=True);self.db=local/'view.sqlite';self.events=self.directory/'events.jsonl';self.lockfile=local/'write.lock';self.lock=threading.RLock();self.actions=actions
        with connect(self.db) as c:
            c.executescript('''PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS reviews(stage TEXT,id TEXT,input_sha TEXT,revision INTEGER,status TEXT,verdict TEXT,actions TEXT,rationale TEXT,reviewer TEXT,reference_seen INTEGER,updated_at TEXT,PRIMARY KEY(stage,id));
            CREATE INDEX IF NOT EXISTS review_status ON reviews(status,stage,id);
            CREATE TABLE IF NOT EXISTS samples(pk INTEGER PRIMARY KEY,stage TEXT,id TEXT,split TEXT,group_id TEXT,text TEXT,context TEXT,input_sha TEXT,source TEXT,chars INTEGER,machine_choice TEXT,ambiguity REAL DEFAULT 0,disagreement INTEGER DEFAULT 0,abstained INTEGER DEFAULT 0,UNIQUE(stage,id));
            CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY,event TEXT);''')
            columns={r['name'] for r in c.execute('PRAGMA table_info(audit)')}
            if 'stage' not in columns:
                c.execute('ALTER TABLE audit ADD COLUMN stage TEXT');c.execute('ALTER TABLE audit ADD COLUMN id TEXT')
                c.execute("UPDATE audit SET stage=coalesce(json_extract(event,'$.payload.stage'),'manual'),id=json_extract(event,'$.payload.id')")
            c.execute('CREATE INDEX IF NOT EXISTS audit_sample ON audit(stage,id,seq DESC)')
            review_columns={r['name'] for r in c.execute('PRAGMA table_info(reviews)')}
            for name,kind in [('binary_risk','TEXT'),('evidence_sufficient','INTEGER')]:
                if name not in review_columns:c.execute(f'ALTER TABLE reviews ADD COLUMN {name} {kind}')
            c.execute("INSERT OR IGNORE INTO meta VALUES('offset','0')");c.execute("INSERT OR IGNORE INTO meta VALUES('seq','0')")
        self.sync()

    def _apply(self,c,event):
        payload=event['payload'];kind=event['kind']
        if kind=='sample.created':
            c.execute('INSERT INTO samples(stage,id,split,group_id,text,context,input_sha,source,chars) VALUES(?,?,?,?,?,?,?,?,?)',('manual',payload['id'],'unsplit',payload['group_id'],payload['text'],canonical(payload['context']),payload['input_sha256'],'人工构建',len(payload['text'])))
        elif kind=='annotation.saved':
            c.execute('INSERT INTO reviews(stage,id,input_sha,revision,status,verdict,actions,rationale,reviewer,reference_seen,updated_at,binary_risk,evidence_sufficient) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(stage,id) DO UPDATE SET input_sha=excluded.input_sha,revision=excluded.revision,status=excluded.status,verdict=excluded.verdict,actions=excluded.actions,rationale=excluded.rationale,reviewer=excluded.reviewer,reference_seen=excluded.reference_seen,updated_at=excluded.updated_at,binary_risk=excluded.binary_risk,evidence_sufficient=excluded.evidence_sufficient',(payload['stage'],payload['id'],payload['input_sha256'],payload['revision'],payload['status'],payload['verdict'],canonical(payload['actions']),payload['rationale'],payload['reviewer'],int(payload['reference_seen']),event['timestamp'],payload.get('binary_risk'),payload.get('evidence_sufficient')))
        else:raise ValidationError('未知人工事件类型')
        c.execute('INSERT INTO audit(seq,event,stage,id) VALUES(?,?,?,?)',(event['seq'],canonical(event),payload.get('stage','manual'),payload['id']))
        c.execute("UPDATE meta SET value=? WHERE key='seq'",(str(event['seq']),))

    def _sync(self,c):
        offset=int(c.execute("SELECT value FROM meta WHERE key='offset'").fetchone()[0]);seq=int(c.execute("SELECT value FROM meta WHERE key='seq'").fetchone()[0])
        size=self.events.stat().st_size if self.events.exists() else 0
        if size<offset:raise ValidationError('人工事件账本被截短；请恢复账本后重建人工索引，不要覆盖现有数据。')
        if size==offset:return
        with self.events.open('rb') as f:
            f.seek(offset)
            for line in f:
                if not line.endswith(b'\n'):raise ValidationError('人工事件账本末行不完整，请恢复该账本。')
                event=json.loads(line);identity=event.pop('event_sha256',None)
                if identity!=hashlib.sha256(canonical(event).encode()).hexdigest() or event['seq']!=seq+1:raise ValidationError('人工事件顺序或身份损坏')
                event['event_sha256']=identity;self._apply(c,event);seq+=1
            c.execute("UPDATE meta SET value=? WHERE key='offset'",(str(f.tell()),))

    @contextlib.contextmanager
    def transaction(self):
        with self.lock,self.lockfile.open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);c=connect(self.db)
            try:
                c.execute('BEGIN IMMEDIATE');self._sync(c);yield c;c.commit()
            except BaseException:c.rollback();raise
            finally:c.close();fcntl.flock(lock,fcntl.LOCK_UN)

    def sync(self):
        with self.transaction():pass

    def _append(self,c,kind,payload):
        seq=int(c.execute("SELECT value FROM meta WHERE key='seq'").fetchone()[0])+1
        event={'seq':seq,'event_id':uuid.uuid4().hex,'kind':kind,'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'payload':payload};event['event_sha256']=hashlib.sha256(canonical(event).encode()).hexdigest();raw=(canonical(event)+'\n').encode()
        with self.events.open('ab') as f:
            f.write(raw);f.flush();os.fsync(f.fileno());offset=f.tell()
        self._apply(c,event);c.execute("UPDATE meta SET value=? WHERE key='offset'",(str(offset),));return event

    def save(self,sample,payload):
        if payload.get('input_sha256')!=sample['input_sha']:raise ConflictError('样本输入身份已变化，请重新载入。')
        expected=payload.get('expected_revision')
        if type(expected) is not int or expected<0:raise ValidationError('缺少有效修订号')
        status=payload.get('status');verdict=payload.get('verdict');rationale=payload.get('rationale','');reviewer=payload.get('reviewer','');actions=payload.get('actions',{})
        if status not in ['draft','review','gold'] or verdict not in [None,'benign','suspicious','malicious']:raise ValidationError('人工状态或风险选择不正确')
        if not isinstance(rationale,str) or len(rationale)>20000 or not isinstance(reviewer,str) or len(reviewer)>100:raise ValidationError('理由或署名长度不正确')
        if not isinstance(actions,dict) or set(actions)-set(self.actions) or any(v is not None and type(v) is not bool for v in actions.values()):raise ValidationError('行为只能为是、否或未判定')
        if type(payload.get('reference_seen',False)) is not bool:raise ValidationError('模型参考状态不正确')
        if status=='gold' and (len(rationale.strip())<4 or not reviewer.strip()):raise ValidationError('确认金标需要至少4个字符的判断理由和审阅署名。')
        with self.transaction() as c:
            old=c.execute('SELECT revision,reference_seen,binary_risk,evidence_sufficient FROM reviews WHERE stage=? AND id=?',(sample['stage'],sample['id'])).fetchone();revision=old['revision'] if old else 0
            if expected!=revision:raise ConflictError('此样本已在另一窗口更新。请重新载入最新修订后继续，当前修改没有覆盖。')
            binary=payload.get('binary_risk',old['binary_risk'] if old else None)
            prior_evidence=old['evidence_sufficient'] if old else None
            evidence=payload.get('evidence_sufficient',bool(prior_evidence) if prior_evidence is not None else None)
            if binary not in [None,'non_malicious','malicious'] or evidence is not None and type(evidence) is not bool:raise ValidationError('二分类或证据充分性选择不正确')
            if binary is not None and evidence is not True:raise ValidationError('证据充分后才能确认二分类；证据不足或未判定时请保留未判定。')
            if status=='gold' and evidence is True and binary is None:raise ValidationError('已选择证据充分，请完成二分类或将证据充分性保留未判定。')
            if status=='gold' and verdict is None and evidence is None and not any(type(v) is bool for v in actions.values()):raise ValidationError('确认金标需要至少一个明确人工判断的任务。')
            result={'stage':sample['stage'],'id':sample['id'],'input_sha256':sample['input_sha'],'revision':revision+1,'status':status,'verdict':verdict,'binary_risk':binary,'evidence_sufficient':evidence,'actions':{a:actions.get(a) for a in self.actions},'rationale':rationale.strip(),'reviewer':reviewer.strip(),'reference_seen':bool(old and old['reference_seen'] or payload.get('reference_seen',False))}
            event=self._append(c,'annotation.saved',result)
        return {**result,'updated_at':event['timestamp']}

    def create(self,payload):
        text=payload.get('text');context=payload.get('context');group=payload.get('group_id','');reviewer=payload.get('reviewer','')
        if not isinstance(text,str) or not text.strip() or len(text)>1_000_000:raise ValidationError('请输入命令原文，长度不超过100万字符。')
        try:context=normalize_context(context)
        except ValueError as error:raise ValidationError(str(error))
        if not isinstance(group,str) or len(group)>256 or not isinstance(reviewer,str) or len(reviewer)>100:raise ValidationError('分组或署名不正确')
        identity=input_sha(text,context);sid='manual-'+identity;group=group.strip() or hashlib.sha256(canonical([sid]).encode()).hexdigest()
        result={'id':sid,'text':text,'context':context,'group_id':group,'input_sha256':identity,'created_by':reviewer.strip()}
        with self.transaction() as c:
            if c.execute('SELECT 1 FROM samples WHERE id=?',(sid,)).fetchone():raise ConflictError('这条原文与上下文已经存在于人工样本中。')
            self._append(c,'sample.created',result)
        return {'stage':'manual','id':sid}

    def history(self,stage,sid):
        self.sync()
        with connect(self.db) as c:
            return [json.loads(r['event']) for r in c.execute('SELECT event FROM audit WHERE stage=? AND id=? ORDER BY seq DESC LIMIT 20',(stage,sid))]
