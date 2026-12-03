"""查看一条 Stage3 样本，或按任务流式读取训练数据（只读）。

在仓库根目录运行 python3 scripts/read_stage3.py show <完整样本ID> 查看原文、上下文、来源和 Jev 的 17 项回答。加 --history 可查看该输入的全部历史标注。

python3 scripts/read_stage3.py train risk 按输入逐行输出 JSONL。任务可选 risk（原三分类）、binary（独立二分类）或 actions（16 项行为）。读取器选择 jev-1.14.0 对应任务的唯一可用记录，多条匹配时报错。labels 保留原生 choice 或历史 value；valid 是此读取器的消费策略：unknown 和 null 为 false，二分类仅证据充分时为 true。缺少二分类记录的输入保留，annotation_id 和标签为 null。训练时按字段使用 valid；所有行保留原始 group_id，不预先切分。
"""
import argparse
import gzip
import json
import sys
from pathlib import Path

from verify_stage3 import full_jev

BASE = Path(__file__).resolve().parents[1] / "stage3"
MODEL = "jev-1.14.0"


def rows(manifest, view):
    for shard in manifest[view]["files"]:
        with gzip.open(BASE / shard["path"], "rt", encoding="utf-8") as stream:
            for line in stream:
                yield json.loads(line)


def select(records, actions, binary=False):
    matches = []
    for record in records:
        if record["model"] != MODEL or record["status"] != "available":
            continue
        if binary:
            if record["record_kind"] != "native_binary_risk":
                continue
        elif not full_jev(record, actions):
            continue
        matches.append(record)
    if len(matches) > 1 or (not binary and not matches):
        raise ValueError("样本未能唯一匹配指定教师及协议")
    return matches[0] if matches else None


def training_row(data, records, actions, task):
    record = select(records, actions, binary=task == "binary")
    answers = record["response"]["answers"] if record else {}
    fields = {"binary": ["binary_risk"], "risk": ["verdict"], "actions": actions}[task]
    labels = {}
    valid = {}
    for field in fields:
        answer = answers.get(field, {})
        value = answer.get("choice", answer.get("value"))
        labels[field] = value
        valid[field] = value is not None and value != "unknown"
    if task == "binary":
        valid["binary_risk"] = answers.get("evidence_sufficient", {}).get("choice") == "yes"
    return {**data, "task": task, "labels": labels, "valid": valid,
            "annotation_id": record["annotation_id"] if record else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show", help="按完整 ID 查看原文、主教师回答和来源")
    show.add_argument("id")
    show.add_argument("--history", action="store_true", help="包含全部历史标注")
    train = commands.add_parser("train", help="向标准输出写入 JSONL，每个输入一行")
    train.add_argument("task", choices=["risk", "binary", "actions"])
    args = parser.parse_args()
    manifest = json.loads((BASE / "manifest.json").read_text())
    actions = json.loads((BASE / "taxonomy.json").read_text())["actions"]
    showing = args.command == "show"
    views = ["data", "annotations", "provenance"] if showing else ["data", "annotations"]
    for data, annotations, *sources in zip(*(rows(manifest, v) for v in views), strict=True):
        if any(row["id"] != data["id"] for row in [annotations, *sources]):
            raise ValueError("视图 ID 错位")
        if showing and data["id"] != args.id:
            continue
        records = json.loads(annotations["annotations_json"])
        if showing:
            record = select(records, actions)
            source = json.loads(sources[0]["source_json"])
            original = source["source_record"]
            provenance = original.get("source", {}).get("provenance", {})
            summary = {k: provenance[k] for k in ("origin", "source", "source_run") if provenance.get(k)}
            result = {**data, "source": {**source["source"], "subset": original.get("subset"), **summary},
                      "model": record["model"], "record_kind": record["record_kind"],
                      "policy": record["policy"], "answers": record["response"]["answers"]}
            if args.history:
                result["history"] = records
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return
        print(json.dumps(training_row(data, records, actions, args.task), ensure_ascii=False))
    if showing:
        parser.exit(1, "未找到该 Stage3 ID\n")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        sys.stdout = None
