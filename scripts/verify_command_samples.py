"""通用命令样本独立核验：先元数据清点，再核对最终归集；不执行或推理样本。"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import sqlite3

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
    other = {}; all_tables = list(benchmark) + benchmark_data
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
    return dict(benchmark_table_files=len(benchmark)+len(benchmark_data), benchmark_artifact_table_files=len(benchmark),
                benchmark_data_table_files=len(benchmark_data), benchmark_families=families, other_worktrees=other,
                table_files=all_tables, table_inventory_sha256=sha(canonical(all_tables)),
                queue_schema_inventory=schemas,
                existing_manifest_sha256=manifests, registered_reference_origins=registered,
                metadata_only=True, sample_payloads_opened=False, protected_labels_examined=False,
                scope='当前物化表与已登记来源；文件数不等于新增输入数，非历史穷尽性声明')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--inventory-only', action='store_true'); args = p.parse_args()
    found = inventory()
    report = dict(schema='shellguard-command-samples-independent-review-v1',
                  status='inventory_complete_export_review_pending', inventory=found,
                  initial_importer_findings=[
                      dict(source_sha256='23d44aec6e77d6f5cd9cd90fa8aabcd9edf1fa547119141ccf8ecd5e967c5295',
                           finding='private-public-dedup-exports-private-origin-and-blob-links',
                           synthetic_reproduction={'merged_sample_private':0,'origin_links':2,'merged_blob_private':0},
                           sample_payload='仅自编静态占位符；未读取个人或保护内容', status='reported_pending_final_revision'),
                      dict(finding='initial-source-scan-omits-sqlite-parquet-other-worktrees-and-observations-json',
                           status='reported_pending_final_revision')],
                  final_schema_verified=False, coverage_complete=False, training_ready=False,
                  production_accepted=False, new_teacher_calls=0, model_calls=0, shell_executions=0,
                  audit_script_sha256=sha(Path(__file__).read_bytes()))
    (ROOT / 'COMMAND_SAMPLES_REVIEW.json').write_bytes(json.dumps(report, ensure_ascii=False, indent=2).encode() + b'\n')
    print(json.dumps(dict(status=report['status'], benchmark_table_files=found['benchmark_table_files'],
                         other_worktrees=found['other_worktrees'], final_schema_verified=False), ensure_ascii=False))
    if not args.inventory_only: raise SystemExit('最终schema尚未核验；请先使用--inventory-only')


if __name__ == '__main__':
    main()
