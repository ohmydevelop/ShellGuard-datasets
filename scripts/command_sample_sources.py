"""额外物化来源适配；只读一致快照/流式投影，不执行语料或调用模型。"""
from collections import Counter
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
WORKS = ROOT.parent
BENCH = WORKS / 'ShellGuard-deployment-benchmark'
QUEUES = ('binary-risk/labels.sqlite', 'supported-domain/queue.sqlite', 'semantics/teacher.sqlite',
          'coverage-supplement/queue.sqlite', 'semantic-repair-20261105/queue.sqlite',
          'semantic-repair-20261105/queue-broad-pilot.sqlite', 'semantic-repair-20261105/contrast-topup/queue.sqlite')
OTHER_ROOTS = ('ShellGuard', 'ShellGuard-bash-scratch', 'ShellGuard-tokenizer-study',
               'ShellGuard-dapt-pilot', 'ShellGuard-dapt-validation')
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', 'site-packages', 'target', 'lib', 'lib64',
             'include', 'rustlib', 'deps', 'incremental', 'models', '.venv', 'venv'}
ENCODED = {'input_ids', 'attention_mask', 'special_tokens_mask', 'token_type_ids', 'position_ids',
           'code_tokens', 'context_tokens', 'embeddings', 'hidden_states', 'input_cache', 'consumer'}
SECRET_KEYS = {'api_key','apikey','private_key','client_secret','access_token','refresh_token','credentials'}
SOURCE_KEYS = {'id', 'group_id', 'family_id', 'root_id', 'source_group_id', 'split', 'source_split',
               'proposed_consumer_split', 'source_id', 'source', 'source_path', 'category', 'variant',
               'parent_id', 'lineage_id', 'base_payload_sha256', 'original_payload_sha256', 'label_source',
               'expected_risk', 'risk_expected', 'risk_label', 'label', 'expected_actions', 'human_gold'}
INPUT_COLUMNS = {'text', 'input_kind', 'executable', 'argv', 'context', 'context_json', 'input',
                 'original_input', 'raw_input', 'row', 'case', 'candidate', 'snapshot', 'request',
                 'original_text', 'raw_text', 'command', 'shell_command', 'script', 'code', 'prompt'}


def _core():
    import import_command_samples
    return import_command_samples


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''): h.update(block)
    return h.hexdigest()


def origin_of(path):
    try: return path.relative_to(WORKS).as_posix()
    except ValueError: return str(path)


def decode(value):
    if isinstance(value, str):
        try: return json.loads(value)
        except ValueError: pass
    return value


def scrub_cache(value, derived=False, headers=False):
    if isinstance(value, dict):
        forbidden = ENCODED | _core().FORBIDDEN | {'targets','consumer_targets_unchanged'}
        return {k:scrub_cache(v, derived or k=='observed_targets', k.lower() in ('headers','request_headers','response_headers'))
                for k,v in value.items() if k not in forbidden and k.lower() not in SECRET_KEYS
                and not (headers and k.lower() in ('authorization','proxy-authorization','cookie','set-cookie','x-api-key'))
                and not (derived and (k=='mask' or k=='label' or k.endswith('_mask') or k.endswith('_masks')))}
    if isinstance(value, list): return [scrub_cache(v, derived, headers) for v in value]
    return value


def preserve(store, kind, value, origin, private=False):
    """原生result不经过父clean丢observed_targets；编码缓存单独去除并声明。"""
    parsed = decode(value); safe = scrub_cache(parsed)
    if isinstance(value, str) and safe == parsed: content = value
    elif safe == parsed: content = canonical(value)
    else: content = canonical({'source_record_sha256': digest(value.encode() if isinstance(value,str) else canonical(parsed).encode()),
                              'source_hash_kind':'utf8_bytes' if isinstance(value,str) else 'canonical_record',
                              'excluded_model_cache_fields': True, 'retained': safe})
    return store.blob(kind, content, origin, private=private, raw=True)


def _meta(row, inherited=None, input_only=False):
    result = dict(inherited or {})
    if isinstance(row, dict): result.update({k:v for k,v in row.items() if k in SOURCE_KEYS})
    if input_only:
        for k in tuple(result):
            if k in {'label', 'risk_label', 'risk_expected', 'expected_risk', 'expected_actions'}: result.pop(k)
    return result


def project(store, row, origin, locator, private=False, inherited=None, input_only=False):
    """只认显式原输入字段；不从student输出、logits或解释文字构造输入。"""
    if not isinstance(row, dict): return []
    core = _core(); meta = _meta(row, inherited, input_only); found = []
    attrs = dict((inherited or {}).get('_attrs', {}))
    attrs.update({k:row[k] for k in ('source','source_path','upstream_id','cwd','environment_sha256','timestamp','event_id','frequency') if k in row})
    meta['_attrs'] = attrs
    inp = core.normal_input(row)
    if input_only and any(k in row for k in ('original_text','raw_text','original_input','raw_input')): inp = None
    if inp is None:
        for key in ('original_text', 'raw_text', 'command', 'shell_command', 'script', 'code'):
            if isinstance(row.get(key), str): inp = {'input_kind': 'shell_source', 'text': row[key]}; break
    if inp is not None:
        context = core.context_of(row) if 'context' in row or 'context_json' in row else (inherited or {}).get('_context')
        metadata = {k:v for k,v in meta.items() if not k.startswith('_')}
        found.append(store.sample(inp, context, origin, locator, metadata, private=private))
        if input_only and attrs: preserve(store, 'original_input_projection_attributes', attrs, origin+'#'+locator, private)
    carry = dict(meta)
    if 'context' in row or 'context_json' in row: carry['_context'] = core.context_of(row)
    for key in ('input', 'original_input', 'raw_input', 'base_input', 'row', 'case', 'candidate', 'request_base', 'request_variant'):
        value = row.get(key)
        if isinstance(value, dict): found.extend(project(store, value, origin, locator+'/'+key, private, carry, input_only))
    snapshot = row.get('snapshot')
    if isinstance(snapshot, dict): found.extend(project(store, snapshot, origin, locator+'/snapshot', private, carry, input_only))
    request = row.get('request')
    if isinstance(request, dict):
        value = core.teacher_input(request)
        if value:
            found.append(store.sample(value[0], value[1], origin, locator+'/request',
                                      {k:v for k,v in meta.items() if not k.startswith('_')}, private=private))
        else: found.extend(project(store, request, origin, locator+'/request', private, carry, True))
    return sorted(set(found))


def observation(store, alias, value, origin, locator, private=False, ids=()):
    reference = preserve(store, 'original_teacher_observation', value, origin+'#'+locator, private)
    record = {'record_kind': 'source_original_observation', 'source': origin+'#'+locator,
              'source_record_id': reference, 'private_local_only': private, 'human_gold': False}
    parsed = decode(value)
    if isinstance(parsed, dict):
        # provider probabilities/answers are original, never consumer masks or student scores.
        raw = parsed.get('raw_jev', parsed.get('response', parsed))
        if isinstance(raw, dict) and any(k in raw for k in ('answers','choices','output','logprobs')):
            record['record_kind'] = 'native_teacher'; record['response'] = scrub_cache(raw)
    candidates = set(ids)
    if not candidates and isinstance(alias, str):
        candidates.update(r[0] for r in store.db.execute('SELECT sid FROM aliases WHERE alias=?', (alias,)))
    if len(candidates) == 1: store.observe(next(iter(candidates)), record, private=private)
    else:
        store.db.execute('INSERT INTO pending(alias,origin,locator,record) VALUES(?,?,?,?)',
                         (alias if isinstance(alias, str) else '', origin, locator, canonical(record)))


def _inventory(store, origin, record):
    old = store.db.execute('SELECT record FROM inventory WHERE origin=?', (origin,)).fetchone()
    if old: record = {'prior_disposition': json.loads(old[0]).get('disposition'), **record}
    store.db.execute('INSERT OR REPLACE INTO inventory(origin,record) VALUES(?,?)', (origin, canonical(dict(record, origin=origin))))


def _physical(path):
    return {suffix or 'main': {'sha256': file_sha(p), 'bytes': p.stat().st_size}
            for suffix in ('', '-wal') if (p := Path(str(path)+suffix)).is_file()}


def sqlite_source(store, path):
    origin = origin_of(path); before = _physical(path); started = time.monotonic(); counts = Counter(); mentions = 0
    with tempfile.TemporaryDirectory(prefix='sg-command-source-') as folder:
        snapshot = Path(folder)/'snapshot.sqlite'
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=30) as source, sqlite3.connect(snapshot) as target:
            source.execute('PRAGMA query_only=ON')
            def progress(status, remaining, total):
                if time.monotonic()-started > 120: raise TimeoutError('source_backup_timeout')
            source.backup(target, pages=256, progress=progress, sleep=.01)
        snapshot_sha = file_sha(snapshot)
        with sqlite3.connect(snapshot.resolve().as_uri()+'?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row; db.execute('PRAGMA query_only=ON')
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            families = {}
            if 'families' in tables:
                for r in db.execute('SELECT * FROM families'):
                    value = dict(r); families[value.get('id', value.get('key'))] = value
                    preserve(store, 'source_family_relationship', value, origin+'#families/'+str(value.get('id', value.get('key'))))
            for table in ('cases', 'candidates', 'jobs', 'generation', 'generation_history', 'processing_events'):
                if table not in tables: continue
                columns = {r[1] for r in db.execute('PRAGMA table_info("'+table+'")')}
                wanted = [c for c in ('id','input_sha256','family','family_key','split','category','signature','job','phase','topic','status','error','input','row','evidence','result','protocol_identity','event') if c in columns]
                if not wanted: continue
                for sequence, item in enumerate(db.execute('SELECT '+','.join('"'+c+'"' for c in wanted)+' FROM "'+table+'"'), 1):
                    row = dict(item); locator = table+'/'+str(row.get('id', sequence)); counts[table] += 1
                    family = families.get(row.get('family', row.get('family_key')), {})
                    group = family.get('group_id', family.get('id', family.get('key', row.get('family', row.get('family_key')))))
                    meta = _meta(row, {'group_id':group} if group is not None else {})
                    if 'split' not in meta and family.get('split') is not None: meta['split'] = family['split']
                    ids = []
                    for key in ('input','row'):
                        value = decode(row.get(key))
                        if isinstance(value, str): value = {'text':value}
                        if isinstance(value, dict): ids.extend(project(store, value, origin, locator+'/'+key, inherited=meta))
                    mentions += len(ids)
                    status = {k:v for k,v in row.items() if k not in ('input','row','result')}
                    preserve(store, 'source_queue_status_or_request', status, origin+'#'+locator)
                    result = row.get('result')
                    if result is not None:
                        if table in ('cases','candidates','jobs'):
                            observation(store, row.get('input_sha256', row.get('id')), result, origin, locator+'/result', ids=ids)
                        else:
                            preserve(store, 'original_generation_or_processing', result, origin+'#'+locator+'/result')
                    if table == 'processing_events' and row.get('event') is not None:
                        preserve(store, 'source_processing_event', row['event'], origin+'#'+locator+'/event')
        assert file_sha(snapshot) == snapshot_sha, 'read_only_snapshot_changed'
    _inventory(store, origin, dict(sha256=snapshot_sha, physical_sources_before=before, physical_sources_after=_physical(path),
               snapshot_method='sqlite_backup_query_only', consistent_snapshot=True, disposition='queue_inputs_and_original_observations',
               table_rows=dict(counts), source_rows=sum(counts.values()), input_mentions=mentions, private_local_only=False,
               excluded_tables=['meta','sqlite_internal'], note='只读backup含WAL；不复制凭证meta或consumer矩阵'))
    store.db.commit()


def parquet_rows(path):
    try: import pyarrow.parquet as pq
    except ImportError as error: raise RuntimeError('Parquet需要已有pyarrow解释器，禁止静默跳过') from error
    source = pq.ParquetFile(path)
    columns = sorted(set(source.schema_arrow.names) - (ENCODED | _core().FORBIDDEN | {'targets','consumer_targets_unchanged','logits','features','predictions'}))
    for batch in source.iter_batches(batch_size=128, columns=columns):
        yield from batch.to_pylist()


def table_source(store, path, private=False, input_only=False):
    origin = origin_of(path); before = path.stat(); digest_before = file_sha(path); count = mentions = 0
    def rows():
        if path.suffix == '.parquet': yield from parquet_rows(path); return
        if path.suffix == '.arrow': raise RuntimeError('Arrow来源需明确适配，禁止静默跳过')
        if path.suffix in ('.csv','.tsv'):
            with path.open(encoding='utf8', newline='') as stream: yield from csv.DictReader(stream, delimiter='\t' if path.suffix=='.tsv' else ',')
            return
        with (gzip.open(path, 'rt', encoding='utf8') if path.name.endswith('.gz') else path.open(encoding='utf8')) as stream:
            for line in stream:
                if line.strip(): yield json.loads(line)
    for count, row in enumerate(rows(), 1):
        if not isinstance(row, dict): continue
        ids = project(store, row, origin, str(count), private=private, input_only=input_only); mentions += len(ids)
        if not input_only:
            # 保留来源属性，不保留数组缓存或以consumer目标作为教师。
            attributes = {k:v for k,v in row.items() if k not in ENCODED}
            ref = preserve(store, 'original_source_attributes', attributes, origin+'#'+str(count), private)
            weak = {k:row[k] for k in ('label','risk_level','risk_categories','weak_label','source_label','expected_risk','expected_actions') if k in row}
            if weak and len(ids)==1:
                store.observe(ids[0], {'record_kind':'source_expectation','source':origin+'#'+str(count),
                                      'claims':weak,'source_record_id':ref,'human_gold':False}, private=private)
        if count % 2000 == 0: store.db.commit()
    after = path.stat()
    if (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns) or digest_before!=file_sha(path):
        raise ValueError('external_source_changed')
    _inventory(store, origin, dict(sha256=digest_before, bytes=after.st_size, source_rows=count, input_mentions=mentions,
               disposition=('input_only_projection_no_student_scores' if input_only else 'external_source_inputs_and_attributes') if mentions else 'no_recognized_original_input',
               private_local_only=private, retained_student_predictions=False))
    store.db.commit()


def external_tables():
    for name in OTHER_ROOTS:
        root = WORKS/name
        if not root.exists(): continue
        for base, dirs, names in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.endswith(('-env','-venv'))]
            for filename in names:
                path = Path(base)/filename
                if not path.is_symlink() and filename.endswith(('.jsonl','.jsonl.gz','.csv','.tsv','.parquet','.arrow')): yield path


def is_private(path):
    return any(v in str(path) for v in ('scheduled-task-scan','history-scan','local_workstation','local-observation','local-exec','exec-shadow','routed-shadow'))


def cache_only(path):
    s = str(path)
    return path.name in ('history.jsonl','metrics.jsonl','runner-ssh.jsonl','transport-recovery.jsonl') or any(v in s for v in ('/cache-','/cache/','/features/','/training/','/experiment/'))


def extra_json(store):
    base = BENCH/'artifacts/production-readiness-20261106'
    for path in sorted(base.rglob('*.json')):
        s = path.as_posix()
        if not ('/observations/' in s or '/teacher-facts-pilot/' in s or '/routed-teacher-pilot/' in s): continue
        if any(v in s for v in ('/scores/','/model/','/tokenizer/')): continue
        raw = path.read_text(encoding='utf8'); value = json.loads(raw); origin = origin_of(path)
        reference = preserve(store, 'original_teacher_record_or_protocol', raw, origin)
        if isinstance(value, dict):
            request = value.get('request', value)
            visible = _core().teacher_input(request)
            ids = []
            if visible: ids = [store.sample(visible[0], visible[1], origin, 'request', _meta(value))]
            if 'observed_targets' in value or 'raw_jev' in value or 'answers' in value:
                observation(store, value.get('id', value.get('input_sha256')), value, origin, 'native', ids=ids)
        _inventory(store, origin, dict(sha256=digest(raw.encode()), bytes=path.stat().st_size,
                   disposition='original_teacher_record_or_protocol', source_record_id=reference, private_local_only=False))
    store.db.commit()


def collect(store):
    """仅由父resume调用一次；不得独立执行真实收集或父main。"""
    store.db.execute('CREATE TABLE IF NOT EXISTS command_sample_adapter_run(id INTEGER PRIMARY KEY,state TEXT,source_sha256 TEXT)')
    if store.db.execute('SELECT 1 FROM command_sample_adapter_run').fetchone(): raise ValueError('extra_sources_already_started')
    identity = file_sha(Path(__file__))
    store.db.execute('INSERT INTO command_sample_adapter_run VALUES(1,?,?)', ('started', identity)); store.db.commit()
    try:
        for relative in QUEUES:
            path = BENCH/'artifacts'/relative
            if path.is_file(): sqlite_source(store, path)
        candidates = set(external_tables()) | set((BENCH/'artifacts').rglob('*.parquet'))
        for folder in (BENCH/'artifacts', BENCH/'data'):
            for path in folder.rglob('*'):
                if path.is_file() and path.name.endswith(('.jsonl','.jsonl.gz')):
                    disposition = _core().classify(path.relative_to(BENCH))
                    if disposition in ('consumer_model_view_excluded','consumer_cache_or_prediction_excluded'): candidates.add(path)
                    if is_private(path): candidates.add(path)
        for path in sorted(candidates):
            if path.is_symlink(): continue
            if cache_only(path):
                _inventory(store, origin_of(path), dict(sha256=file_sha(path), bytes=path.stat().st_size,
                           disposition='model_matrix_or_transport_history_excluded', private_local_only=is_private(path))); continue
            text = path.as_posix()
            projection = is_private(path) or any(v in text for v in ('prediction','/scores/','/evaluation','/performance/','/consumer/','/assets/','/view/','/MODEL_VIEWS/'))
            if path.is_relative_to(BENCH) and path.suffix != '.parquet': projection = True
            table_source(store, path, private=is_private(path), input_only=projection)
        extra_json(store)
        store.db.execute('UPDATE command_sample_adapter_run SET state=? WHERE id=1', ('complete',)); store.db.commit()
    except BaseException:
        store.db.rollback(); store.db.execute('UPDATE command_sample_adapter_run SET state=? WHERE id=1', ('failed',)); store.db.commit(); raise
    return {'adapter_sha256':identity, 'status':'extra_sources_complete', 'new_model_calls':0, 'sample_execution':False}
