---
license: other
configs:
- config_name: corpus
  data_files:
  - {split: train, path: data/train-*.jsonl.gz}
  - {split: validation, path: data/validation-*.jsonl.gz}
  - {split: test, path: data/test-*.jsonl.gz}
  default: true
- config_name: syntax
  data_files:
  - {split: train, path: annotations/train-*.jsonl.gz}
  - {split: validation, path: annotations/validation-*.jsonl.gz}
  - {split: test, path: annotations/test-*.jsonl.gz}
dataset_info:
- config_name: corpus
  features:
  - {name: id, dtype: string}
  - {name: text, dtype: string}
  - {name: group_id, dtype: string}
- config_name: syntax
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
---
# Stage2 Shell语料

209,133条原文，保留原split：train 181,891、validation 13,788、test 13,454。data每行仅含 `id/text/group_id`。

annotations按相同split和行序保存可选CST事实：`id/dialect/parse_status/eligible/text_eligible/ignore_reasons/nodes`。节点为 `type/span/parent/field/flags`；span是UTF-8字节半开区间，parent是本行节点数组索引或null。保持原语法资格，不把未验收标注晋升为人工gold；不合格方言不能用作已知监督。

provenance按ID保存原来源、原分组与元信息；catalog文件保存来源许可、采集revision和证据。原始标注规范身份保留在manifest中，不需要历史数据目录。语法工具许可见NOTICE.json，不代表全部来源采用统一许可。

独立HF配置为corpus和syntax；根仓库配置为stage2和stage2_syntax。原文字节、样本ID、分组和split保持不变。不绑定模型或Tokenizer，训练工程自行编码。禁止执行样本Shell。
