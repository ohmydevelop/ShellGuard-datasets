---
license: other
configs:
- config_name: samples
  data_files:
  - {split: unsplit, path: data/*.jsonl.gz}
  default: true
- config_name: annotations
  data_files:
  - {split: unsplit, path: annotations/*.jsonl.gz}
- config_name: provenance
  data_files:
  - {split: unsplit, path: provenance/*.jsonl.gz}
dataset_info:
- config_name: samples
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
- config_name: annotations
  features:
  - {name: id, dtype: string}
  - {name: input_sha256, dtype: string}
  - {name: annotations_json, dtype: string}
- config_name: provenance
  features:
  - {name: id, dtype: string}
  - {name: source_json, dtype: string}
---
# Stage3 完整原始标注数据

44,761条不同输入，全部具备Jev风险与16行为的完整概率，覆盖100%、缺口0；尚未划分train/validation/test。

## 三个视图

- data：`id/text/context/group_id`，原文、可信上下文与关系闭包分组，不含消费端最终训练标签。
- annotations：`id/input_sha256/annotations_json`，JSON字符串内保存所有原始教师记录、概率、confidence、实际模型、协议与请求身份。失败记录和后续补充回答同时保留，不选最高分、不覆盖旧回答。
- provenance：`id/source_json`，保留来源原记录、原上下文/分组、解析事实、全局关系键和历史证据；路径与快照身份仅作记录，不需要存在同名旧目录。

三视图包含相同行序与全部ID。按ID和规范JSON形式的 `text/context` SHA严格连接。原文、上下文、分组、所有回答与来源内容均保持完整，不能执行Shell。

## 标签与概率

原始choice/value/probabilities/confidence不受0.85等本地接受门槛处理。阈值、标签映射、软目标、mask、损失权重、采样及划分由使用者决定。

native_classification/native_completion保留原生回答；stored_classification保留历史保存值，其中value可能经原客户端处理；native_verdict_review是风险/攻击证据/授权判断，不冒充16行为回答。reference_only是教师引用，不是软标签。

旧Action二元yes/no与新三元yes/no/unknown分别保存，不补unknown=0；confidence不替换为最大概率。原生unknown、历史null和传输失败含义不同；保留的37条历史超时不构成当前概率缺口，因为对应输入已有独立成功补充回答。

完整概率100%不等于没有教师弃权、已校准正确率100%或人工gold。模型快照、原始协议标识和来源版本必须作为证据保留。

source-cases保存744条规则原测试来源；reverse只表示原规则匹配期望，不表示恶意或正常。NOTICE.json保存已知许可与缺失状态，不扩大再分发授权。

独立HF配置为samples、annotations、provenance；根仓库为stage3、stage3_annotations、stage3_provenance。独立校验：`python3 scripts/verify_stage3.py stage3`。检查只使用当前文件中的来源和协议，不依赖历史数据或运行缓存。

## 独立二分类观察

追加42,473条 `native_binary_risk` 教师记录，独立保存恶意/非恶意原生概率与证据充分性回答，不从三分类推算，不覆盖旧回答。该任务仅覆盖本轮消费端训练、开发与校准人口；其余输入保留完整原三分类与16行为概率。消费者决定证据不足掩码及阈值。教师原生概率、confidence和弃权均原样保留，不声明人工gold。
