"""通用命令样本独立核验：先元数据清点，再核对最终归集；不执行或推理样本。"""
import argparse
import contextlib
from collections import Counter, defaultdict
import copy
import hashlib
import gzip
import json
import io
import os
from pathlib import Path
import re
import sqlite3
import tempfile

FORBIDDEN = {'input_ids','attention_mask','special_tokens_mask','token_type_ids','position_ids','token_length',
             'code_tokens','context_tokens','fits_model','model_reference','tokenizer','tokenizer_identity',
             'verdict_label','verdict_mask','action_labels','action_masks','action_mask','quality_action_mask',
             'quality_verdict_mask','model_output','type_id','field_id','role_id','parent_type_id'}

ROOT = Path(__file__).resolve().parents[1]
WORKS = ROOT.parent
BENCH = WORKS / 'ShellGuard-deployment-benchmark'
TABLE_SUFFIXES = ('.jsonl.gz', '.jsonl', '.ndjson', '.sqlite', '.parquet', '.arrow', '.csv', '.tsv')
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', 'site-packages', 'target', 'lib', 'lib64',
             'include', 'rustlib', 'deps', 'incremental', 'models', '.venv', 'venv'}
MANIFESTS = ('stage2/manifest.json', 'stage2/reference/manifest.json', 'stage3/manifest.json',
             'stage3/reference/manifest.json', 'stage3/reference/coverage_supplement/manifest.json',
             'stage3/reference/semantic_contrasts/manifest.json')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def path_role(path):
    s = str(path).lower()
    if '/external-risk-deps/' in s: return 'dependency_test_data_excluded'
    if '/finetune-tokens/' in s: return 'model_cache_or_training_history_review_exclusion'
    if '/.runtime/' in s and any(v in s for v in ('blind-review-node-export','local-observer','local-pilot','production-pilot-')) and 'production-pilot-fixture' not in s:
        return 'local_only_input_projection_no_student_predictions'
    if any(v in s for v in ('history-scan', 'local-exec/', 'exec-shadow/', 'routed-shadow/', 'local_workstation', 'local-observation', 'scheduled-task-scan')):
        return 'local_only_input_projection_no_student_predictions'
    if path.name in ('reviews.sqlite', 'runner-ssh.jsonl', 'transport-recovery.jsonl'):
        return 'exclude_service_state'
    if any(v in s for v in ('/cache-', '/cache/', '/features/', '/training/', '/experiment/')) or path.name in ('history.jsonl', 'metrics.jsonl'):
        return 'model_cache_or_training_history_review_exclusion'
    if any(v in s for v in ('/evaluation/', '/scores/', 'predictions', '/performance/', 'scores.jsonl', 'preflight-cli-response', 'release-cli-raw')):
        return 'student_prediction_excluded_input_coverage_still_required'
    if path.suffix == '.sqlite':
        return 'queue_or_teacher_store_requires_schema_adapter'
    if any(v in s for v in ('confirmation', 'holdout', '/test', 'reserved', 'pre-seal')):
        return 'sealed_identity_mechanical_only'
    if any(v in s for v in ('response', 'requests', 'observations')):
        return 'source_record_or_mixed_observation_requires_adapter'
    return 'materialized_input_or_provenance_candidate'


def scan(root):
    tables = []; families = defaultdict(Counter)
    if not root.exists(): return tables, {}
    for base, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.endswith(('-env', '-venv'))]
        for name in names:
            path = Path(base) / name
            if path.is_symlink(): continue
            suffix = next((v for v in (*TABLE_SUFFIXES, '.json') if name.endswith(v)), None)
            if suffix is None: continue
            relative = path.relative_to(root)
            family = relative.parts[0] if len(relative.parts) > 1 else '.'
            families[family][suffix] += 1
            if suffix in TABLE_SUFFIXES:
                info = path.stat()
                tables.append(dict(path=str(path), bytes=info.st_size, suffix=suffix, preliminary_role=path_role(path)))
    return sorted(tables, key=lambda x:x['path']), {k:dict(v) for k,v in sorted(families.items())}


def registered_sources():
    manifests = {}; sources = []
    for name in MANIFESTS:
        path = ROOT / name; raw = path.read_bytes(); value = json.loads(raw)
        manifests[name] = dict(sha256=sha(raw), schema=value.get('schema'))
        if name == 'stage3/reference/manifest.json':
            for field in ('sources', 'engineering_sources', 'bash_protocol_sources'):
                for row in value.get(field, []):
                    p = Path(row['path'])
                    sources.append(dict(manifest=name, field=field, path=str(p), registered_sha256=row['sha256'],
                                        origin_exists=p.exists(), bytes=p.stat().st_size if p.exists() else None,
                                        interpretation='已登记来源；旧路径不存在不等于现有归档缺失'))
            row = value.get('bash_workload_source')
            if row:
                p = Path(row['path']); sources.append(dict(manifest=name, field='bash_workload_source', path=str(p),
                    registered_sha256=row['sha256'], origin_exists=p.exists(), bytes=p.stat().st_size if p.exists() else None))
    return manifests, sources


def inventory():
    benchmark, families = scan(BENCH / 'artifacts')
    benchmark_data, _ = scan(BENCH / 'data')
    runtime_all, _ = scan(BENCH / '.runtime')
    dependency_tests=[r for r in runtime_all if r['preliminary_role']=='dependency_test_data_excluded']
    benchmark_runtime=[r for r in runtime_all if r['preliminary_role']!='dependency_test_data_excluded']
    other = {}; all_tables = list(benchmark) + benchmark_data + benchmark_runtime
    for name in ('ShellGuard', 'ShellGuard-bash-scratch', 'ShellGuard-tokenizer-study', 'ShellGuard-dapt-pilot', 'ShellGuard-dapt-validation'):
        rows, _ = scan(WORKS / name)
        other[name] = dict(table_files=len(rows), preliminary_roles=dict(Counter(r['preliminary_role'] for r in rows)))
        all_tables.extend(rows)
    manifests, registered = registered_sources()
    schemas = []
    for relative in ('binary-risk/labels.sqlite', 'supported-domain/queue.sqlite', 'semantics/teacher.sqlite',
                     'coverage-supplement/queue.sqlite', 'semantic-repair-20261105/queue.sqlite',
                     'semantic-repair-20261105/queue-broad-pilot.sqlite', 'semantic-repair-20261105/contrast-topup/queue.sqlite'):
        path = BENCH / 'artifacts' / relative
        with sqlite3.connect('file:' + str(path) + '?mode=ro&immutable=1', uri=True) as db:
            tables = {name:[row[1] for row in db.execute('PRAGMA table_info("' + name.replace('"', '""') + '")')]
                      for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        wal = Path(str(path) + '-wal')
        schemas.append(dict(path=str(path), schema_only=True, table_columns=tables, wal_present=wal.exists(),
                            wal_bytes=wal.stat().st_size if wal.exists() else None))
    return dict(benchmark_table_files=len(benchmark)+len(benchmark_data)+len(benchmark_runtime), benchmark_artifact_table_files=len(benchmark),
                benchmark_data_table_files=len(benchmark_data), benchmark_runtime_table_files=len(benchmark_runtime),
                benchmark_runtime_all_table_files=len(runtime_all),dependency_test_tables_excluded=len(dependency_tests),
                excluded_dependency_test_metadata=dependency_tests,
                service_state_sqlite_excluded=sum(r['suffix']=='.sqlite' and r['preliminary_role']=='exclude_service_state' for r in all_tables),
                benchmark_families=families, other_worktrees=other,
                table_files=all_tables, table_inventory_sha256=sha(canonical(all_tables)),
                queue_schema_inventory=schemas,
                existing_manifest_sha256=manifests, registered_reference_origins=registered,
                metadata_only=True, sample_payloads_opened=False, protected_labels_examined=False,
                scope='当前物化表与已登记来源；文件数不等于新增输入数，非历史穷尽性声明')


def _need(value, code):
    if not value: raise ValueError('command_samples:'+code)


def _json(raw):
    def unique(pairs):
        result = {}
        for k,v in pairs:
            _need(k not in result, 'duplicate_json_key'); result[k] = v
        return result
    return json.loads(raw, object_pairs_hook=unique, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('command_samples:nonfinite_json')))


def _hex(value):
    return isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value) is not None


def _safe(base, relative):
    _need(isinstance(relative,str) and relative and not Path(relative).is_absolute(), 'relative_path')
    path = base/relative
    _need('..' not in Path(relative).parts and path.resolve().is_relative_to(base), 'path_escape')
    _need(path.is_file() and not any(p.is_symlink() for p in [path,*path.parents] if p!=base.parent), 'ordinary_file_required')
    return path


def _file_sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1048576),b''): h.update(chunk)
    return h.hexdigest()


def _private_origin(origin):
    if '/.runtime/' in origin and any(v in origin for v in ('blind-review-node-export','local-observer','local-pilot','production-pilot-')) and 'production-pilot-fixture' not in origin:
        return True
    return any(v in origin for v in ('scheduled-task-scan','history-scan','runtime-guard/','local-exec',
                                      'exec-shadow','routed-shadow','local_workstation','local-observation'))


def _no_cache(value, derived=False, headers=False):
    if isinstance(value,dict):
        for key,item in value.items():
            _need(key not in FORBIDDEN and key not in {'input_cache','consumer_targets_unchanged'}, 'model_cache_field')
            _need(key.lower() not in {'api_key','apikey','private_key','client_secret','access_token','refresh_token','credentials'}, 'credential_field')
            _need(not(headers and key.lower() in {'authorization','proxy-authorization','cookie','set-cookie','x-api-key'}), 'credential_header')
            _need(not(derived and (key in ('mask','label') or key.endswith('_mask') or key.endswith('_masks'))), 'derived_consumer_target')
            _no_cache(item, derived or key=='observed_targets', key.lower() in ('headers','request_headers','response_headers'))
    elif isinstance(value,list):
        for item in value: _no_cache(item,derived,headers)


def _source_content(text):
    # 原始失败响应允许无效/非标准JSON；检查所有重复键的结构，不能覆盖掉凭证或缓存。
    def pairs(values):
        out={}
        for key,value in values:
            _no_cache({key:value});out[key]=value
        return out
    try: value=json.loads(text,object_pairs_hook=pairs)
    except json.JSONDecodeError: return
    _no_cache(value)
    return value


def _probability_digest(value):
    values=[]
    def visit(item,path):
        if isinstance(item,dict):
            for key in sorted(item):
                child=item[key]
                if key in ('observed_targets','targets','consumer_targets_unchanged','input_cache'):continue
                if key in ('probabilities','probability','confidence','logprob','logprobs','top_logprobs','native_probability','risk_probabilities','action_probabilities'):
                    values.append([path+[key],sha(canonical(child))])
                else:visit(child,path+[key])
        elif isinstance(item,list):
            for i,child in enumerate(item):visit(child,path+[i])
    visit(value,[])
    return sha(canonical(values)) if values else None


def _response_candidates(value):
    yield value
    if isinstance(value,dict):
        for key in ('retained','raw_jev','response','result','original_response','observation'):
            if isinstance(value.get(key),dict):yield from _response_candidates(value[key])


def _view(base, info):
    _need(isinstance(info.get('files'),list) and info['files'], 'view_files')
    total = 0; whole = hashlib.sha256()
    for item in info['files']:
        path = _safe(base,item['path']); _need(_file_sha(path)==item['sha256'], 'compressed_sha')
        if 'bytes' in item: _need(path.stat().st_size==item['bytes'],'file_bytes')
        h = hashlib.sha256(); count = 0
        with gzip.open(path,'rb') as stream:
            for line in stream:
                _need(line.endswith(b'\n') and bool(line.strip()), 'jsonl_boundary')
                h.update(line); whole.update(line); count += 1
                row = _json(line); _need(isinstance(row,dict), 'row_object'); yield row
        _need(count==item['rows'] and h.hexdigest()==item['uncompressed_sha256'],'part_rows_or_sha'); total+=count
    _need(total==info['rows'] and whole.hexdigest()==info['content_sha256'], 'view_rows_or_sha')


def verify(base):
    """仅依赖base内四视图与元数据的标准库校验；错误不含输入正文或标签。"""
    _need(not Path(base).is_symlink(),'ordinary_base_required')
    base = Path(base).resolve(); manifest = _json(_safe(base,'manifest.json').read_bytes())
    _need(manifest.get('schema')=='shellguard-command-samples-reference-v1','schema')
    _need(manifest.get('identity')==sha(canonical({k:v for k,v in manifest.items() if k!='identity'})), 'manifest_identity')
    for k in ('model_independent','reference_only','main_stage3_unchanged','source_copies_retained'): _need(manifest.get(k) is True,k)
    for k in ('human_gold','training_ready','production_accepted','sample_execution'): _need(manifest.get(k) is False,k)
    _need(manifest.get('new_model_calls')==0,'model_calls')
    private = manifest.get('private_local_only'); _need(type(private) is bool,'private_scope')
    usage = 'local_reference_only' if private else 'reference_only'
    for item in manifest['metadata_files']:
        path = _safe(base,item['path']); _need(_file_sha(path)==item['sha256'],'metadata_sha')
    _need({'README.md','schema.json','source_inventory.json'} <= {r['path'] for r in manifest['metadata_files']},'metadata_coverage')
    _need(_file_sha(_safe(base,'source_inventory.json'))==manifest['source_inventory_sha256'],'inventory_sha')
    source_inventory = _json((base/'source_inventory.json').read_bytes()); seen = set()
    for row in source_inventory:
        _need(isinstance(row.get('origin'),str) and row['origin'] not in seen,'source_origin_unique'); seen.add(row['origin'])
        _need(_hex(row.get('sha256')) and isinstance(row.get('disposition'),str) and row['disposition'],'source_disposition')
        _need(row.get('private_local_only') is private,'inventory_scope')
        _need(private or not _private_origin(row['origin']),'private_inventory_in_public')
    views = manifest['views']; _need(set(views)=={'data','annotations','provenance','source_records'},'four_views')
    observations = 0; blobs = 0; provenance_links = 0; probability_checks=0; unlinked_probability_records=0
    with tempfile.TemporaryDirectory(prefix='sg-command-verify-',dir=os.environ.get('TMPDIR') or '/var/tmp') as tmp:
        with sqlite3.connect(Path(tmp)/'verify.sqlite') as db:
            db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; CREATE TABLE inputs(id TEXT PRIMARY KEY,groups_json TEXT,splits_json TEXT); CREATE TABLE members(view TEXT,id TEXT,PRIMARY KEY(view,id)); CREATE TABLE blobs(id TEXT PRIMARY KEY); CREATE TABLE refs(id TEXT PRIMARY KEY); CREATE TABLE native_refs(id TEXT,fingerprint TEXT,PRIMARY KEY(id,fingerprint));')
            for row in _view(base,views['data']):
                _need(set(row)=={'id','input_kind','text','executable','argv','context_json','group_ids','source_splits','existing_dataset_ids','usage'},'data_fields')
                _need(_hex(row['id']) and row['usage']==usage,'input_identity_or_scope')
                _need(isinstance(row['context_json'],str),'context_json'); context=_json(row['context_json'])
                if row['input_kind']=='exec_argv':
                    _need(row['text'] is None and isinstance(row['executable'],str) and isinstance(row['argv'],list) and all(isinstance(v,str) for v in row['argv']),'typed_argv')
                    inp={k:row[k] for k in ('input_kind','executable','argv')}
                else:
                    _need(row['input_kind'] in ('shell_source','legacy_exec_text','text_fixture') and isinstance(row['text'],str) and row['executable'] is None and row['argv'] is None,'source_text')
                    inp={k:row[k] for k in ('input_kind','text')}
                _need(sha(canonical({'input':inp,'context':context}))==row['id'],'input_sha')
                for field in ('group_ids','source_splits','existing_dataset_ids'):
                    _need(isinstance(row[field],list) and all(isinstance(v,str) for v in row[field]) and row[field]==sorted(set(row[field])),field)
                try: db.execute('INSERT INTO inputs VALUES(?,?,?)',(row['id'],canonical(row['group_ids']).decode(),canonical(row['source_splits']).decode()))
                except sqlite3.IntegrityError: raise ValueError('command_samples:duplicate_input') from None
            for name,field in [('annotations','annotations_json'),('provenance','source_json')]:
                for row in _view(base,views[name]):
                    _need(set(row)=={'id',field} and isinstance(row[field],str),'joined_fields')
                    entry=db.execute('SELECT groups_json,splits_json FROM inputs WHERE id=?',(row['id'],)).fetchone(); _need(entry is not None,'orphan_view_id')
                    try: db.execute('INSERT INTO members VALUES(?,?)',(name,row['id']))
                    except sqlite3.IntegrityError: raise ValueError('command_samples:duplicate_view_id') from None
                    value=_json(row[field])
                    if name=='annotations':
                        _need(isinstance(value,list),'annotations_list')
                        for record in value:
                            _need(isinstance(record,dict) and record.get('human_gold') is False and record.get('private_local_only') is private,'annotation_claim_or_scope')
                            _no_cache(record); observations+=1
                            for k in ('source_record_id','request_source_id','response_source_id'):
                                if k in record: _need(_hex(record[k]),'source_ref'); db.execute('INSERT OR IGNORE INTO refs VALUES(?)',(record[k],))
                            fingerprint=_probability_digest(record.get('response'))
                            if fingerprint:
                                ref=record.get('response_source_id',record.get('source_record_id'))
                                if ref:db.execute('INSERT OR IGNORE INTO native_refs VALUES(?,?)',(ref,fingerprint))
                                else:unlinked_probability_records+=1
                    else:
                        _need(value.get('human_gold') is False and value.get('training_ready') is False and value.get('source_independence') is None,'provenance_claims')
                        records=value.get('records'); _need(isinstance(records,list) and records,'provenance_records')
                        groups=set(); splits=set()
                        for record in records:
                            _need(record.get('usage')==usage and _hex(record.get('record_sha256')),'provenance_scope_or_sha')
                            _need(isinstance(record.get('origin'),str) and (private or not _private_origin(record['origin'])),'private_origin_in_public')
                            _need(record.get('not_training_approval') is True and record.get('human_gold') is False,'source_not_gold')
                            if record.get('original_group_id') is not None: groups.add(str(record['original_group_id']))
                            if record.get('original_split') is not None: splits.add(str(record['original_split']))
                            provenance_links+=1
                        _need(canonical(sorted(groups)).decode()==entry[0] and canonical(sorted(splits)).decode()==entry[1],'source_group_split_union')
                        sealed=any(any(w in s.lower() for w in ('confirmation','holdout','test','reserved','seal')) for s in splits)
                        _need(value.get('sealed_source_relationship') is sealed,'sealed_identity')
            for row in _view(base,views['source_records']):
                _need(set(row)=={'source_id','kind','content_utf8','origins_json'} and isinstance(row['content_utf8'],str),'blob_fields')
                _need(row['source_id']==sha(row['content_utf8'].encode()),'blob_sha')
                kinds=_json(row['kind']); origins=_json(row['origins_json'])
                _need(isinstance(kinds,list) and kinds and all(isinstance(v,str) for v in kinds),'blob_kinds')
                _need(isinstance(origins,list) and origins and all(isinstance(v,str) for v in origins),'blob_origins')
                _need(private or all(not _private_origin(v) for v in origins),'private_blob_origin_in_public')
                payload=_source_content(row['content_utf8'])
                expected=[r[0] for r in db.execute('SELECT fingerprint FROM native_refs WHERE id=?',(row['source_id'],))]
                if expected:
                    candidates={_probability_digest(v) for v in _response_candidates(payload)}
                    _need(all(v in candidates for v in expected),'native_probability_binding');probability_checks+=len(expected)
                try: db.execute('INSERT INTO blobs VALUES(?)',(row['source_id'],))
                except sqlite3.IntegrityError: raise ValueError('command_samples:duplicate_blob') from None
                blobs+=1
            count=db.execute('SELECT count(*) FROM inputs').fetchone()[0]
            _need(count==manifest['rows']==views['data']['rows'],'total_inputs')
            _need(all(views[name]['rows']==count for name in ('annotations','provenance')),'joined_view_population')
            _need(db.execute('SELECT count(*) FROM refs WHERE id NOT IN (SELECT id FROM blobs)').fetchone()[0]==0,'missing_source_blob')
    return {'rows':count,'views':4,'annotation_records':observations,'provenance_links':provenance_links,'source_records':blobs,
            'source_inventory_files':len(source_inventory),'private_local_only':private,'human_gold':False,'training_ready':False,
            'source_paths_required':False,'model_independent':True,'sealed_labels_summarized':False,
            'source_linked_probability_payloads_checked':probability_checks,'probability_payloads_without_direct_ref':unlinked_probability_records}


def self_test():
    """只创建临时占位数据；不调用collect或父main，不读取任何真实样本。"""
    import import_command_samples as parent
    from unittest.mock import patch
    checks=[]
    with tempfile.TemporaryDirectory(prefix='sg-command-fixture-') as tmp:
        root=Path(tmp); store=parent.Store(root/'store.sqlite')
        source='public-fixture'; private_source='history-scan/synthetic-fixture'
        sid=store.sample({'input_kind':'shell_source','text':'static-placeholder'},None,source,'1',{'id':'old-id','group_id':'g','split':'confirmation'})
        store.sample({'input_kind':'exec_argv','executable':'/bin/printf','argv':['printf','%s','literal-placeholder']},{'fixture':None},source,'2',{'group_id':'g2','split':'train'})
        store.sample({'input_kind':'shell_source','text':'static-placeholder'},None,private_source,'1',{'group_id':'private-g'},private=True)
        blob=store.blob('fixture_response',{'confidence':None,'probabilities':{'unknown':None}},source,raw=False)
        store.blob('fixture_response',{'confidence':None,'probabilities':{'unknown':None}},private_source,private=True)
        store.observe(sid,{'record_kind':'fixture_original','source_record_id':blob,'source':source,'response':{'confidence':None,'probabilities':{'unknown':None}}},private=False)
        store.observe(sid,{'record_kind':'fixture_original','source_record_id':blob,'source':private_source},private=True)
        for origin,private in [(source,False),(private_source,True)]:
            store.db.execute('INSERT INTO inventory VALUES(?,?)',(origin,json.dumps({'origin':origin,'sha256':'a'*64,'disposition':'synthetic_fixture','private_local_only':private})))
        with contextlib.redirect_stdout(io.StringIO()):
            parent.export(store,root/'public'); parent.export(store,root/'local',True)
        public=root/'public'; verify(public); verify(root/'local'); checks.extend(['public-four-view','private-origin-observation-blob-isolation'])
        def content(base,name):
            m=_json((base/'manifest.json').read_bytes()); return list(_view(base,m['views'][name]))
        def change(base,name,rows):
            m=_json((base/'manifest.json').read_bytes()); m['views'][name]=parent.gz_view(base,name,rows)
            m['identity']=sha(canonical({k:v for k,v in m.items() if k!='identity'})); (base/'manifest.json').write_bytes(canonical(m)+b'\n')
        mutations=[]
        rows=content(public,'data'); rows[1]['context_json']='NaN'; mutations.append(('nonfinite-context','data',rows))
        rows=content(public,'data'); rows[0]['id']='0'*64; mutations.append(('input-sha-tamper','data',rows))
        rows=content(public,'annotations')
        for row in rows:
            values=_json(row['annotations_json'])
            if values:values[0]['response']['probabilities']['unknown']=0;row['annotations_json']=canonical(values).decode()
        mutations.append(('native-probability-tamper','annotations',rows))
        rows=content(public,'source_records'); rows[0]['content_utf8']=canonical({'quality_action_mask':[True]}).decode(); rows[0]['source_id']=sha(rows[0]['content_utf8'].encode()); mutations.append(('quality-mask-excluded','source_records',rows))
        rows=content(public,'source_records'); rows[0]['content_utf8']=canonical({'headers':{'Authorization':'synthetic-not-a-secret'}}).decode(); rows[0]['source_id']=sha(rows[0]['content_utf8'].encode()); mutations.append(('credential-header-excluded','source_records',rows))
        rows=content(public,'source_records'); rows[0]['content_utf8']=canonical({'sample_id':'fixture','model_output':{'risk_probability':.9}}).decode(); rows[0]['source_id']=sha(rows[0]['content_utf8'].encode()); mutations.append(('student-output-excluded','source_records',rows))
        rows=content(public,'provenance'); value=_json(rows[0]['source_json']);value['records'][0]['origin']='history-scan/private-placeholder';rows[0]['source_json']=canonical(value).decode();mutations.append(('private-origin-public-rejected','provenance',rows))
        rows=content(public,'provenance')
        for row in rows:
            value=_json(row['source_json'])
            if value['sealed_source_relationship']: value['sealed_source_relationship']=False;row['source_json']=canonical(value).decode()
        mutations.append(('sealed-relationship-preserved','provenance',rows))
        for name,view,rows in mutations:
            # 独立临时复制，不依赖旧工作树，清单全部重新绑定后仍须拒绝内容错误。
            import shutil
            target=root/name;shutil.copytree(public,target);change(target,view,rows)
            if view=='source_records':
                old_rows=content(public,'source_records');mapping={old['source_id']:new['source_id'] for old,new in zip(old_rows,rows)}
                annotations=content(target,'annotations')
                for row in annotations:
                    values=_json(row['annotations_json'])
                    for value in values:
                        for key in ('source_record_id','request_source_id','response_source_id'):
                            if value.get(key) in mapping:value[key]=mapping[value[key]]
                    row['annotations_json']=canonical(values).decode()
                change(target,'annotations',annotations)
            try: verify(target)
            except ValueError as error:
                expected={'nonfinite-context':'nonfinite_json','input-sha-tamper':'input_sha','quality-mask-excluded':'model_cache_field',
                          'native-probability-tamper':'native_probability_binding',
                          'credential-header-excluded':'credential_header','student-output-excluded':'model_cache_field','private-origin-public-rejected':'private_origin_in_public',
                          'sealed-relationship-preserved':'sealed_identity'}[name]
                _need(str(error)=='command_samples:'+expected,'fixture_wrong_rejection');checks.append(name)
            else: raise AssertionError('fixture_not_rejected:'+name)
        target=root/'bad-sha';import shutil;shutil.copytree(public,target)
        m=_json((target/'manifest.json').read_bytes());p=target/m['views']['data']['files'][0]['path'];p.write_bytes(p.read_bytes()+b'corrupt')
        try: verify(target)
        except ValueError: checks.append('compressed-sha-tamper')
        else: raise AssertionError('compressed_sha_accepted')
        target=root/'opaque-failure';shutil.copytree(public,target);rows=content(target,'source_records')
        raw='{"original_failed_probability":NaN}'
        rows.append({'source_id':sha(raw.encode()),'kind':canonical(['original_failed_response']).decode(),
                     'content_utf8':raw,'origins_json':canonical(['public-fixture#failed']).decode()})
        change(target,'source_records',rows);verify(target);checks.append('original-invalid-response-preserved')
        store.db.close()
    return {'passed':len(checks),'checks':checks,'real_inputs_read':False,'collect_invoked':False,'parent_main_invoked':False}


def adapter_self_test():
    """适配器临时fixture；不调用collect，不读取真实队列或其他工作树。"""
    import command_sample_sources as adapter
    import import_command_samples as parent
    import pyarrow as pa
    import pyarrow.parquet as pq
    checks=[]
    with tempfile.TemporaryDirectory(prefix='sg-command-adapter-fixture-') as tmp:
        root=Path(tmp);store=parent.Store(root/'target.sqlite')
        writer=sqlite3.connect(root/'source.sqlite');writer.execute('PRAGMA journal_mode=WAL');writer.execute('PRAGMA wal_autocheckpoint=0')
        writer.execute('CREATE TABLE cases(id TEXT,family TEXT,split TEXT,input TEXT,result TEXT,status TEXT)')
        native={'answers':{'fixture':{'confidence':None,'probabilities':{'unknown':None}}},'input_ids':[42],'verdict_mask':True}
        for i in range(2): writer.execute('INSERT INTO cases VALUES(?,?,?,?,?,?)',(str(i),'declared-g','train',json.dumps({'text':'wal-placeholder-'+str(i)}),json.dumps(native),'done'))
        writer.commit();adapter.sqlite_source(store,root/'source.sqlite');writer.close()
        _need(store.db.execute('SELECT count(*) FROM samples').fetchone()[0]==2,'fixture_wal_snapshot');checks.append('sqlite-backup-includes-wal')
        row={'id':'outer','group_id':'original-group','split':'holdout','context':{'fixture':None},
             'original_input':{'executable':'/bin/bash','argv':['-bash','-c','static-placeholder']},
             'text':'student-view-not-input','label':1,'risk_probabilities':{'malicious':.99}}
        ids=adapter.project(store,row,'private-fixture','1',private=True,input_only=True)
        _need(len(ids)==1,'fixture_original_input')
        payload,context=store.db.execute('SELECT payload,context FROM samples WHERE id=?',(ids[0],)).fetchone()
        _need(_json(payload)['argv'][0]=='-bash' and _json(context)=={'fixture':None},'fixture_argv_context')
        metadata=_json(store.db.execute('SELECT metadata FROM origins WHERE sid=?',(ids[0],)).fetchone()[0])
        _need(metadata['original_group_id']=='original-group' and metadata['original_split']=='holdout','fixture_source_split_group')
        _need(store.db.execute('SELECT count(*) FROM observations WHERE private=1').fetchone()[0]==0,'fixture_no_student_scores')
        checks.extend(['original-only-projection','typed-context-group-split','private-input-no-student-score'])
        response={'raw_jev':{'answers':{'fixture':{'confidence':None,'probabilities':{'unknown':None}}}},
                  'observed_targets':{'fixture':{'mask':True,'label':1,'probabilities':{'unknown':None}}},
                  'action_labels':[1],'type_id':2,'headers':{'Authorization':'synthetic-placeholder'}}
        adapter.observation(store,'outer',response,'private-fixture','native',private=True,ids=ids)
        _need(store.db.execute('SELECT count(*) FROM observations WHERE private=1').fetchone()[0]==1,'fixture_private_observation')
        for content, in store.db.execute('SELECT content FROM blobs'):
            value=_json(content);_no_cache(value)
        checks.extend(['private-native-observation','forbidden-cache-and-header-removal'])
        pq.write_table(pa.table({'command':['parquet-placeholder'],'label':['weak-source-claim'],'input_ids':[[999]*4096],'source':['source-attribute']}),root/'source.parquet')
        adapter.table_source(store,root/'source.parquet')
        _need(store.db.execute('SELECT count(*) FROM samples').fetchone()[0]==4,'fixture_parquet')
        checks.append('real-parquet-streamed-column-projection')
        (root/'no-input.jsonl').write_text('{"metric_only":1}\n')
        adapter.table_source(store,root/'no-input.jsonl',input_only=True)
        origin=adapter.origin_of(root/'no-input.jsonl')
        record=_json(store.db.execute('SELECT record FROM inventory WHERE origin=?',(origin,)).fetchone()[0])
        _need(record['disposition']=='no_recognized_original_input' and record['input_mentions']==0,'fixture_no_input_disposition')
        checks.append('no-input-explicit-disposition')
        store.db.close()
    return {'passed':len(checks),'checks':checks,'adapter_sha256':_file_sha(Path(adapter.__file__)),
            'real_sources_read':False,'collect_invoked':False,'parent_main_invoked':False}


def verify_existing_links(base):
    """独立审阅当前仓库旧通用池的输入摘要；不读annotations或按source-ID别名匹配。"""
    base=Path(base).resolve()
    bases=('stage2/data','stage3/data','stage3/reference/data','stage3/reference/semantic_contrasts/data','stage3/reference/coverage_supplement/data')
    def original_input(row):
        if isinstance(row.get('executable'),str) and isinstance(row.get('argv'),list) and all(isinstance(v,str) for v in row['argv']):
            return {k:row[k] for k in ('executable','argv')}|{'input_kind':'exec_argv'}
        if not isinstance(row.get('text'),str):return None
        kind=row.get('input_kind','shell_source')
        if kind=='exec_argv':kind='legacy_exec_text'
        if kind not in ('shell_source','legacy_exec_text','text_fixture'):kind='text_fixture'
        return {'input_kind':kind,'text':row['text']}
    def original_context(row):
        if 'context' in row:return row['context']
        if 'context_json' in row:
            try:return _json(row['context_json'])
            except (ValueError,TypeError):return row['context_json']
        return None
    manifest=_json((base/'manifest.json').read_bytes()); identity=manifest['identity']; hashes={}; old_rows=0; linked=0; total=0; mismatched=0
    with tempfile.TemporaryDirectory(prefix='sg-exact-links-',dir=os.environ.get('TMPDIR') or '/var/tmp') as tmp:
        with sqlite3.connect(Path(tmp)/'links.sqlite') as db:
            db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; CREATE TABLE pairs(input TEXT,id TEXT,PRIMARY KEY(input,id));')
            for relative in bases:
                for path in sorted((ROOT/relative).glob('*.jsonl.gz')):
                    h=hashlib.sha256()
                    with gzip.open(path,'rb') as stream:
                        for line in stream:
                            h.update(line);row=_json(line);inp=original_input(row)
                            if inp is None:continue
                            key=sha(canonical({'input':inp,'context':original_context(row)}))
                            db.execute('INSERT OR IGNORE INTO pairs VALUES(?,?)',(key,row['id']));old_rows+=1
                    hashes[path.relative_to(ROOT).as_posix()]=h.hexdigest()
            for row in _view(base,manifest['views']['data']):
                total+=1;expected=sorted(r[0] for r in db.execute('SELECT id FROM pairs WHERE input=?',(row['id'],)))
                linked+=bool(expected);mismatched+=expected!=row['existing_dataset_ids']
    _need(_json((base/'manifest.json').read_bytes())['identity']==identity,'manifest_changed_during_links')
    _need(mismatched==0,'old_pool_exact_links')
    return {'rows':total,'rows_linked_existing':linked,'rows_without_existing_typed_match':total-linked,
            'mismatched_rows':mismatched,'old_input_rows_mechanically_hashed':old_rows,'old_data_files':len(hashes),
            'old_uncompressed_inputs_sha256_digest':sha(canonical(hashes)),'matching':'exact typed input plus context',
            'source_id_alias_used':False,'risk_labels_read_or_summarized':False,'source_independence_inferred':False,
            'manifest_identity':identity}


def review_coverage(found):
    entries={};identities={}; scopes={}
    for name,base in [('public',ROOT/'stage3/reference/command_samples'),('local',ROOT/'stage3/reference/local_workstation/command_samples')]:
        manifest=_json((base/'manifest.json').read_bytes());identities[name]=manifest['identity']
        for entry in _json((base/'source_inventory.json').read_bytes()):
            origin=entry['origin'];entries[origin]=entry;scopes[origin]=name
    expected=found['table_files']+found['excluded_dependency_test_metadata'];missing=[];dispositions=Counter(); services=0;transport_logs=0;queues=0
    for row in expected:
        origin=Path(row['path']).relative_to(WORKS).as_posix();entry=entries.get(origin)
        if entry is None or not entry.get('disposition'):missing.append(sha(origin.encode()));continue
        dispositions[entry['disposition']]+=1
        if row['preliminary_role']=='exclude_service_state':
            _need('excluded' in entry['disposition'],'service_state_not_excluded')
            if row['suffix']=='.sqlite':services+=1
            else:transport_logs+=1
        if row['preliminary_role']=='dependency_test_data_excluded':_need('excluded' in entry['disposition'],'dependency_test_not_excluded')
        if row['suffix']=='.sqlite' and row['preliminary_role']!='exclude_service_state':
            _need(entry.get('consistent_snapshot') is True and entry.get('snapshot_method')=='sqlite_backup_query_only','queue_snapshot_identity');queues+=1
        if row['preliminary_role']=='local_only_input_projection_no_student_predictions':
            _need(scopes[origin]=='local' and entry.get('private_local_only') is True,'local_source_scope')
    _need(not missing,'materialized_source_coverage')
    checkpoint=_json((ROOT/'.cache/command-samples-import/original-identities.json').read_bytes())
    _need(len(checkpoint)==6 and all(_file_sha(ROOT/name)==expected for name,expected in checkpoint.items()),'original_six_manifest_identity')
    return {'table_sources':len(found['table_files']),'excluded_dependency_test_tables':len(found['excluded_dependency_test_metadata']),
            'all_metadata_dispositions_reviewed':len(expected),'missing_dispositions':0,'dispositions':dict(dispositions),
            'service_state_sqlites_excluded':services,'queue_consistent_backups':queues,'original_six_manifests_unchanged':True,
            'transport_history_tables_excluded':transport_logs,
            'manifest_identities':identities,'no_input_event_files_are_not_missing_samples':True,'protected_labels_summarized':False}


def verify_source_row_probabilities(base):
    """覆盖审阅中的原始行回放；只比较概率摘要，不展示正文或标签，不属于verify(base)依赖。"""
    base=Path(base).resolve();manifest=_json((base/'manifest.json').read_bytes());identity=manifest['identity']
    inventory_rows=_json((base/'source_inventory.json').read_bytes());source_index={r['origin']:r for r in inventory_rows}
    total=0;checked=0;hashes={}
    def candidates(value,depth=0):
        if depth>12:return
        if isinstance(value,dict):
            yield value
            for key in ('annotations_json','annotations','response','raw_jev','raw_response','original_response','result','observation','record','value','data'):
                child=value.get(key)
                if isinstance(child,str):
                    try:child=_json(child)
                    except (ValueError,TypeError):continue
                if isinstance(child,(dict,list)):yield from candidates(child,depth+1)
        elif isinstance(value,list):
            for child in value:yield from candidates(child,depth+1)
    with tempfile.TemporaryDirectory(prefix='sg-source-probability-',dir=os.environ.get('TMPDIR') or '/var/tmp') as tmp:
        with sqlite3.connect(Path(tmp)/'wanted.sqlite') as db:
            db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; CREATE TABLE wanted(file TEXT,line INTEGER,fingerprint TEXT,count INTEGER,PRIMARY KEY(file,line,fingerprint));')
            for row in _view(base,manifest['views']['annotations']):
                for record in _json(row['annotations_json']):
                    if record.get('response_source_id',record.get('source_record_id')):continue
                    fp=_probability_digest(record.get('response'))
                    if fp is None:continue
                    total+=1;locator=record.get('origin_record',record.get('source',''))
                    match=re.fullmatch(r'(.+)#([0-9]+)(?:/.*)?',locator) if isinstance(locator,str) else None
                    _need(match is not None,'unlinked_probability_locator')
                    path=Path(match.group(1));path=path if path.is_absolute() else WORKS/path
                    _need(path.is_relative_to(WORKS) and path.is_file() and not path.is_symlink() and path.name.endswith(('.jsonl','.jsonl.gz')),'unlinked_source_scope')
                    origin=path.relative_to(WORKS).as_posix();_need(origin in source_index,'unlinked_source_inventory')
                    db.execute('INSERT INTO wanted VALUES(?,?,?,1) ON CONFLICT(file,line,fingerprint) DO UPDATE SET count=count+1',(origin,int(match.group(2)),fp))
            for origin, in list(db.execute('SELECT DISTINCT file FROM wanted')):
                path=WORKS/origin;expected=source_index[origin]['sha256'];_need(_file_sha(path)==expected,'original_probability_source_sha')
                hashes[origin]=expected;wanted=defaultdict(dict)
                for line,fp,count in db.execute('SELECT line,fingerprint,count FROM wanted WHERE file=?',(origin,)):wanted[line][fp]=count
                with (gzip.open(path,'rb') if path.name.endswith('.gz') else path.open('rb')) as stream:
                    for number,line in enumerate(stream,1):
                        if number not in wanted:continue
                        value=_json(line);available={_probability_digest(v) for v in candidates(value)}
                        _need(all(fp in available for fp in wanted[number]),'original_probability_row_mismatch')
                        checked+=sum(wanted.pop(number).values())
                _need(not wanted and _file_sha(path)==expected,'original_probability_source_changed')
    _need(total==checked and _json((base/'manifest.json').read_bytes())['identity']==identity,'original_probability_replay_count')
    return {'observations_replayed':checked,'source_files':len(hashes),'source_file_sha256_digest':sha(canonical(hashes)),
            'probabilities_confidence_unknown_compared_as_content_hashes':True,'labels_displayed_or_summarized':False,
            'old_worktrees_needed_for_standalone_verify':False,'source_row_replay_is_separate_review':True,'manifest_identity':identity}


def _review_update(values):
    path=ROOT/'COMMAND_SAMPLES_REVIEW.json'
    report=_json(path.read_bytes()) if path.exists() else {}
    report.update(values);report['audit_script_sha256']=_file_sha(Path(__file__))
    path.write_bytes(json.dumps(report,ensure_ascii=False,indent=2).encode()+b'\n')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--inventory-only', action='store_true'); p.add_argument('--self-test',action='store_true');p.add_argument('--adapter-self-test',action='store_true');p.add_argument('--base',type=Path);args = p.parse_args()
    if args.self_test:
        result=self_test();_review_update({'verifier_fixtures':result});print(json.dumps(result,ensure_ascii=False));return
    if args.adapter_self_test:
        result=adapter_self_test();_review_update({'adapter_fixtures':result});print(json.dumps(result,ensure_ascii=False));return
    if args.inventory_only:
        found=inventory()
        # 不把私有来源路径写进根报告；详细清点只在内存中供有界coverage复核。
        print(json.dumps({k:found[k] for k in ('benchmark_table_files','benchmark_artifact_table_files',
            'benchmark_data_table_files','benchmark_runtime_table_files','dependency_test_tables_excluded',
            'other_worktrees','table_inventory_sha256','metadata_only','protected_labels_examined')},ensure_ascii=False));return
    print(json.dumps(verify(args.base or ROOT/'stage3/reference/command_samples'),ensure_ascii=False))


if __name__ == '__main__':
    main()
