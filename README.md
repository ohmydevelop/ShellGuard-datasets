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
---
# ShellGuard 数据集

本私有仓库仅保留最终的Stage2语料和Stage3完整原始标注数据。数据不绑定模型或Tokenizer；目录不带发布版本号。原始教师模型快照、协议标识和历史来源路径作为证据保留，不是文件依赖。

```text
ShellGuard-datasets/
├── stage2/
│   ├── data/                 # train / validation / test原文
│   ├── annotations/          # 可选CST语法事实
│   ├── provenance/           # 样本来源及来源目录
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
│   ├── coverage.json
│   ├── taxonomy.json
│   ├── features.json
│   ├── manifest.json
│   ├── NOTICE.json
│   └── README.md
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
