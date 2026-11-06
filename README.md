---
license: other
configs:
- config_name: stage2
  data_files:
  - {split: train, path: stage2/data/train-*.jsonl.gz}
  - {split: validation, path: stage2/data/validation-*.jsonl.gz}
  - {split: test, path: stage2/data/test-*.jsonl.gz}
- config_name: stage2_syntax
  data_files:
  - {split: train, path: stage2/annotations/train-*.jsonl.gz}
  - {split: validation, path: stage2/annotations/validation-*.jsonl.gz}
  - {split: test, path: stage2/annotations/test-*.jsonl.gz}
- config_name: stage3
  data_files:
  - {split: unsplit, path: stage3/data/*.jsonl.gz}
  default: true
- config_name: stage3_annotations
  data_files:
  - {split: unsplit, path: stage3/annotations/*.jsonl.gz}
- config_name: stage3_provenance
  data_files:
  - {split: unsplit, path: stage3/provenance/*.jsonl.gz}
- config_name: stage2_reference
  data_files:
  - {split: validation, path: stage2/reference/data/*.jsonl.gz}
- config_name: stage3_reference
  data_files:
  - {split: unsplit, path: stage3/reference/data/*.jsonl.gz}
- config_name: stage3_reference_annotations
  data_files:
  - {split: unsplit, path: stage3/reference/annotations/*.jsonl.gz}
- config_name: stage3_reference_provenance
  data_files:
  - {split: unsplit, path: stage3/reference/provenance/*.jsonl.gz}
- config_name: stage3_reference_reservations
  data_files:
  - {split: unsplit, path: stage3/reference/reservations/*.jsonl.gz}
- config_name: stage3_reference_engineering
  data_files:
  - {split: unsplit, path: stage3/reference/engineering/*.jsonl.gz}
- config_name: stage3_reference_bash_protocol_splits
  data_files:
  - {split: unsplit, path: stage3/reference/bash_protocol_splits/*.jsonl.gz}
- config_name: stage3_reference_bash_workload
  data_files:
  - {split: unsplit, path: stage3/reference/bash_workload/*.jsonl.gz}
- config_name: stage3_reference_commands
  data_files:
  - split: unsplit
    path: stage3/reference/command_samples/data/*.jsonl.gz
- config_name: stage3_reference_commands_annotations
  data_files:
  - split: unsplit
    path: stage3/reference/command_samples/annotations/*.jsonl.gz
- config_name: stage3_reference_commands_provenance
  data_files:
  - split: unsplit
    path: stage3/reference/command_samples/provenance/*.jsonl.gz
- config_name: stage3_reference_commands_source_records
  data_files:
  - split: unsplit
    path: stage3/reference/command_samples/source_records/*.jsonl.gz
dataset_info:
- config_name: stage2
  features:
  - {name: id, dtype: string}
  - {name: text, dtype: string}
  - {name: group_id, dtype: string}
- config_name: stage2_syntax
  features:
  - {name: id, dtype: string}
  - {name: dialect, dtype: string}
  - {name: parse_status, dtype: string}
  - {name: eligible, dtype: bool}
  - {name: text_eligible, dtype: bool}
  - {name: ignore_reasons, list: string}
  - name: nodes
    list:
    - {name: type, dtype: string}
    - {name: span, list: int64}
    - {name: parent, dtype: int64}
    - {name: field, dtype: string}
    - {name: flags, list: string}
- config_name: stage3
  features:
  - {name: id, dtype: string}
  - {name: text, dtype: string}
  - {name: group_id, dtype: string}
  - name: context
    struct:
    - name: authorization
      struct:
      - {name: operations, list: string}
      - {name: resource_scope, dtype: string}
      - {name: state, dtype: string}
    - name: process
      struct:
      - {name: executable, dtype: string}
      - {name: parent_executable, dtype: string}
      - {name: parent_cmdline, dtype: string}
      - {name: network_application_ancestor, dtype: bool}
- config_name: stage3_annotations
  features:
  - {name: id, dtype: string}
  - {name: input_sha256, dtype: string}
  - {name: annotations_json, dtype: string}
- config_name: stage3_provenance
  features:
  - {name: id, dtype: string}
  - {name: source_json, dtype: string}
- config_name: stage2_reference
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "text", "dtype": "string"}
  - {"name": "group_id", "dtype": "string"}
  - {"name": "source_split", "dtype": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: stage3_reference
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "text", "dtype": "string"}
  - {"name": "context_json", "dtype": "string"}
  - {"name": "source_groups", "list": "string"}
  - {"name": "source_splits", "list": "string"}
  - {"name": "primary_ids", "list": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: stage3_reference_annotations
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "annotations_json", "dtype": "string"}
- config_name: stage3_reference_provenance
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "source_json", "dtype": "string"}
- config_name: stage3_reference_reservations
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "text_sha256", "dtype": "string"}
  - {"name": "source_sample_id", "dtype": "string"}
  - {"name": "source_split", "dtype": "string"}
  - {"name": "linked_ids", "list": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: stage3_reference_engineering
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "text", "dtype": "string"}
  - {"name": "language", "dtype": "string"}
  - {"name": "group_id", "dtype": "string"}
  - {"name": "source_split", "dtype": "string"}
  - {"name": "context_json", "dtype": "string"}
  - {"name": "labels_json", "dtype": "string"}
  - {"name": "source_json", "dtype": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: stage3_reference_bash_protocol_splits
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "sample_id", "dtype": "string"}
  - {"name": "source_sample_id", "dtype": "string"}
  - {"name": "source_group_id", "dtype": "string"}
  - {"name": "protocol", "dtype": "string"}
  - {"name": "source_split", "dtype": "string"}
  - {"name": "labels_json", "dtype": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: stage3_reference_bash_workload
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "sample_id", "dtype": "string"}
  - {"name": "text", "dtype": "string"}
  - {"name": "context_json", "dtype": "string"}
  - {"name": "bucket", "dtype": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: stage3_reference_commands
  features:
  - name: id
    dtype: string
  - name: input_kind
    dtype: string
  - name: text
    dtype: string
  - name: executable
    dtype: string
  - name: argv
    list: string
  - name: context_json
    dtype: string
  - name: group_ids
    list: string
  - name: source_splits
    list: string
  - name: existing_dataset_ids
    list: string
  - name: usage
    dtype: string
- config_name: stage3_reference_commands_annotations
  features:
  - name: id
    dtype: string
  - name: annotations_json
    dtype: string
- config_name: stage3_reference_commands_provenance
  features:
  - name: id
    dtype: string
  - name: source_json
    dtype: string
- config_name: stage3_reference_commands_source_records
  features:
  - name: source_id
    dtype: string
  - name: kind
    dtype: string
  - name: content_utf8
    dtype: string
  - name: origins_json
    dtype: string
---
# ShellGuard 数据集

本私有仓库维护最终Stage2语料、Stage3完整原始标注、人工金标，以及从实验工作树归集的独立参考样本。数据不绑定模型或Tokenizer；目录不带发布版本号。原始教师模型快照、协议标识和历史来源路径作为证据保留，不是文件依赖。

```text
ShellGuard-datasets/
├── stage2/
│   ├── data/                 # train / validation / test原文
│   ├── annotations/          # 可选CST语法事实
│   ├── provenance/           # 样本来源及来源目录
│   ├── reference/            # 通用保持评测原文，独立配置
│   ├── features.json
│   ├── manifest.json
│   ├── NOTICE.json
│   └── README.md
├── stage3/
│   ├── data/                 # 全部输入，尚未划分
│   ├── annotations/          # 所有原始教师回答与概率
│   ├── provenance/           # 来源、关系和解析事实
│   ├── policies/             # 原始标注协议
│   ├── source-cases/         # 专家规则原正反用例
│   ├── reference/            # 外部/工程/评测参考及冻结关系
│   ├── coverage.json
│   ├── taxonomy.json
│   ├── features.json
│   ├── manifest.json
│   ├── NOTICE.json
│   └── README.md
├── gold/                     # 人工标注事实与独立HF导出
├── workbench/                # 可视化与人工标注工作台
├── scripts/                  # 完整性与HF加载检查
├── acceptance.json           # 当前数据的保真回执
├── requirements-loader.txt
├── README.md
└── AGENTS.md
```

| HF配置 | 条数 | 用途 |
| --- | ---: | --- |
| `stage2` | 209,133 | `id/text/group_id`；train 181,891 / validation 13,788 / test 13,454 |
| `stage2_syntax` | 209,133 | 可选语法事实，与Stage2按ID连接 |
| `stage3`（默认） | 44,761 | `id/text/context/group_id`，全部不同输入 |
| `stage3_annotations` | 44,761 | Jev风险和16行为概率覆盖100%，缺口0 |
| `stage3_provenance` | 44,761 | 来源和质量事实 |
| `stage2_reference` | 3,760 | 通用保持评测，原validation人口 |
| `stage3_reference` | 21,989 | 分类参考输入，非默认训练主池 |
| `stage3_reference_annotations` / `stage3_reference_provenance` | 各21,989 | 同批参考输入的标签与来源 |
| `stage3_reference_reservations` | 55,522 | 原隔离关系，不是额外原文样本 |

Stage3三个配置是同一批输入的关联视图，不能相加计数；保留的744条规则原用例是来源证据，不是额外微调样本。

## 使用

```bash
git lfs install
git clone https://github.com/ohmydevelop/ShellGuard-datasets.git
cd ShellGuard-datasets
python3 -m pip install -r requirements-loader.txt
python3 scripts/verify.py
python3 scripts/verify.py --deep-stage2
python3 scripts/check_loading.py
```

```python
import json
from datasets import load_dataset

samples = load_dataset(".", name="stage3", streaming=True)["unsplit"]
annotations = load_dataset(".", name="stage3_annotations", streaming=True)["unsplit"]
for sample, annotation in zip(samples, annotations):
    assert sample["id"] == annotation["id"]
    records = json.loads(annotation["annotations_json"])
```

也可独立加载stage2的 `corpus/syntax` 配置、stage3的 `samples/annotations/provenance` 配置，或直接读取JSONL.GZ。严格连接应核对 `id` 和规范JSON形式的 `text/context` 输入SHA。

## 可视化与人工金标

仓库配套本地[数据工作台](workbench/README.md)：数据概览、原文检索、原始教师参考、Stage2语法事实，以及独立人工草稿/复核/确认和HF金标导出。界面支持明暗主题和键盘操作，无需Node或在线模型服务。

```bash
python3 -m workbench.server
```

默认监听 `0.0.0.0:8787`，通过 `http://<主机IP>:8787` 访问（当前 <http://192.168.8.206:8787>）。首次会构建可重建查询索引，后续直接复用。原始stage2/stage3保持只读；人工事实写入[gold](gold/README.md)，未人工确认前不会生成假金标。gold/events.jsonl是持久化人工作业，不应作为缓存删除。

## 数据约定

- 主表保留未改写原文、稳定ID和分组；可信上下文缺失时为null，不能凭来源或生成角色补造。
- 原始 `choice/value/probabilities/confidence`、模型、协议、请求与失败记录均保存；同一输入多次回答不按置信度合并裁决。
- 阈值、硬标签映射、软目标、任务mask、权重、采样和划分由使用者决定。生产端没有0.85接收门槛。
- 教师原生unknown、旧客户端null和请求失败分别保留；未知不能填成负例，confidence不能用最大概率替换。完整概率100%不表示教师没有弃权或人工正确率100%。
- 16个Action描述客观行为，风险判断独立；不同协议的二元/三元Action选项原样保存，不伪造缺失选项或one-hot。
- Stage2保留原split。Stage3未划分，`group_id`为全来源关系闭包；使用者不能按行随机拆相关家族。来源中原冻结评估身份仅作历史证据，若沿用该评估仍需遵守其边界。
- 不保存神经模型Token ID、attention mask、数字头索引或固定训练长度。编码、切窗、掩码及缓存由训练工程维护，不静默截断。
- 可选语法事实的UTF-8字节跨度与父节点数组索引用于原文定位，保持原资格状态，不宣称已人工验收。

## 完整性与许可

`manifest.json`记录分片、内容和元数据身份；`acceptance.json`记录当前实际校验结果。检查只依赖当前数据，加载不依赖旧目录、历史Git、网关或本机工作区。

来源与原始许可见各stage的NOTICE.json及provenance。仓库保持私有，HF格式不扩大再分发范围。机器标注不宣称人工gold或模型安全性能。禁止执行任何样本Shell。

## 工作树样本归集

正式Stage2仍为209,133条，正式Stage3仍为44,761条、完整Jev概率覆盖100%。旧36,409条Stage3、26,639条冻结视图和检查到的Stage2原文副本均已覆盖；模型相关编码/窗口缓存不作为新样本。

- [stage3/reference](stage3/reference/README.md)：38,555条源记录按完整输入归集为21,989条参考输入，其中918条与主数据重合、21,071条尚未在主数据中。包含公开弱标签补充、原test、上游模型回归和工程fixture；不具备全量Jev概率，不进入默认stage3配置，也不计作人工gold。所有来源标签与原split、分组保留，评测边界不因归集而失效。
- [stage2/reference](stage2/reference/README.md)：原Wikitext validation的3,760行通用保持评测文本，不混入Shell训练语料。

参考数据分别通过根目录stage2_reference、stage3_reference、stage3_reference_annotations、stage3_reference_provenance配置加载；stage3_reference_reservations单独加载55,522行原隔离关系，或直接加载各reference目录。可独立运行 `python3 scripts/verify_reference.py`。工作台当前统计正式主数据，参考配置未混入其默认查询索引。活动工作树保留运行副本，所有归集文件是独立普通文件，不是指向工作树的软链接。

工程参考新增Bash/CMD/PowerShell各40条，共120条；仅用于原流水线工程检查，不是可靠风险标签或人工gold，也不计入21,989条分类参考输入和44,761条正式主池。原code字节、语言、runtime、可信上下文、分组和原split完整保留，源行完整JSON在source_json。

Modern Encoders工作树完成模型/结果交接后已移除，模型现从ShellGuard/models/index.json统一查询，实际按encoders/classifiers/experiments组织，源码与报告保留原Git分支。上述来源清单里的旧绝对路径仅作历史证据；所有本仓库样本、标签、上下文和来源payload均为独立文件，不依赖该工作树。bash-scratch及tokenizer-study活动工作树的运行副本继续保留。

Bash研究交接新增两个独立视图：bash_protocol_splits保存原分类及补齐实验的实际冻结人口、分组和命名消费端目标（旧数字头/掩码转成语义名称和true/false/null，不当作原始教师输出）；bash_workload保存72条原性能测试输入与主数据连接，不带模型Token ID或长度缓存。以上不是新增训练样本或新盲测集；原655测试、新holdout及已观察回归边界继续保持，不按行随机重划。主Stage3仍44,761条且概率覆盖不变。

Bash根目录HF配置名为stage3_reference_bash_protocol_splits（124,079条历史关系/目标记录）和stage3_reference_bash_workload（72条性能输入）；独立stage3/reference目录分别为bash_protocol_splits、bash_workload。二者均不增加正式训练主池人数。

定向覆盖补充集已交付2,028条完整输入，位于 [stage3/reference/coverage_supplement](stage3/reference/coverage_supplement/README.md)，覆盖监听/客户端616条、下载执行804条和2–8KiB长脚本608条。它采用独立HF子目录及samples/annotations/provenance三配置，保留完整19任务原生概率和合成家族来源；不改默认Stage3主池、原划分边界或人工金标。监听/客户端、可见载荷下载执行、2–8KiB长脚本是本批覆盖目标，数量以子目录manifest.json为准，候选和处理中数量不视为交付。独立完整性校验：`python3 scripts/verify_coverage_supplement.py stage3/reference/coverage_supplement`；HF逐行核对：`python3 scripts/check_loading.py --supplement-only coverage_supplement`。

补充集的 `provenance.source_json.static_facts.embedded_audit` 保存Python/JavaScript中可静态确定的内嵌代码编译事实，包含5条语法问题及动态/未实现检查的明确状态。全部输入与原生概率保留；数据集不保存固定训练mask，不把未验证当正常，相关家族如何消费由使用者决定。方法、版本和代码随sources交付，三HF配置保持不变。

## 已有命令材料归集

`stage3/reference/command_samples`提供完整typed输入、原生观察、来源关联和请求/回答/协议等四个独立HF视图；根目录新增`stage3_reference_commands`及其`_annotations`、`_provenance`、`_source_records`配置。输入去重但保留旧split、分组、失败、unknown和历史暴露。个人/真实宿主材料只保存在ignored `local_workstation/command_samples`，不进入共享配置。所有新增材料为reference，未自动晋升人工gold或训练人口，默认stage3和44761条主池保持。详见子目录README与逐文件source_inventory.json。

本次归集公开参考集含295,759个完整输入身份，另有547,073条去重来源资料和61,507个逐文件来源清点。按完整typed输入与context连接原Stage2/Stage3通用池，229,273条已有精确匹配，66,486条没有匹配；这不代表独立家族数、教师调用数或可训练人口。个人/真实宿主集合571输入只保存在ignored本地目录，公开同文不公开个人来源。所有原生unknown/null、失败、原split及封存关系保留；source_expectation不能冒充人工gold。
