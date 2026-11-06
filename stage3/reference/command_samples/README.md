---
license: other
configs:
- config_name: samples
  data_files:
  - split: unsplit
    path: data/*.jsonl.gz
  default: true
- config_name: annotations
  data_files:
  - split: unsplit
    path: annotations/*.jsonl.gz
- config_name: provenance
  data_files:
  - split: unsplit
    path: provenance/*.jsonl.gz
- config_name: source_records
  data_files:
  - split: unsplit
    path: source_records/*.jsonl.gz
dataset_info:
- config_name: samples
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
- config_name: annotations
  features:
  - name: id
    dtype: string
  - name: annotations_json
    dtype: string
- config_name: provenance
  features:
  - name: id
    dtype: string
  - name: source_json
    dtype: string
- config_name: source_records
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

# 已有命令样本归集参考集

本集汇合现存物化命令、原生教师观察、生成者意见、失败和来源资料，不是新增人工金标或生产验收。原输入按完整类型、边界和context去重；原split、分组、确认关系及全部来源关联保持。source_expectation是生成/构造者意见，不自动成为恶意或正常标签。unknown/null及失败不映射为负例。

四个独立HF配置：samples完整输入；annotations原生观察与来源意见；provenance来源、分组、划分和历史暴露；source_records完整请求/回答/协议/失败/生成响应和许可等来源。不同来源重复观察是出现记录数，不能当作独立教师调用数。目录自包含，旧活动工作树的副本继续保留；source_inventory.json明确覆盖及排除理由。模型专属编码缓存、消费mask、逐条学生预测和凭证不入通用数据。混合记录只保留通用投影并记录原SHA。

shell_source保留完整原文，不执行、不截断；exec_argv保留executable/argv数组，legacy_exec_text表示旧消费视图丢失过参数边界，不能假称可逆恢复。text_fixture保留协议探测输入，不能据此当Shell训练监督。ID为SHA256(canonical({input:完整typed输入,context:原context}))。existing_dataset_ids仅列完整typed输入与context精确相同的已有Stage2/Stage3样本；复用旧来源ID不能证明同文，原来源ID仍保存在provenance。跨表示同义去重不作推断。主Stage2、44761主Stage3及gold均不变，默认根配置仍为stage3。

封存/确认来源只机械搬运身份、观察和原划分；同文train来源不解除封存关系，使用前仍需审计泄漏。未认证来源独立性；旧模型暴露信息不全不能当新盲测。公开数据仅沿用现有私有仓库范围和来源许可，不扩大再分发权限。发行包补齐的完整原文单列当前采集SHA/包MD5与旧inventory关系，不伪装成过去已物化的快照。
