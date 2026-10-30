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
---
# 执行语义结构对照参考

3,072条构造参考输入，来自百智DeepSeek的24种中性场景素材、16种操作模板、8种文字/执行/控制流/授权变体。没有执行任何样本Shell，不含个人history、真实token、Token ID或模型训练缓存。

data仅含id/text/context_json/group_id。annotations分别保留静态构造预期和JEV独立原生三分类、16行为、二分类及证据充分性概率，共19任务；不覆盖、合并或按置信阈值裁决。provenance保留完整构造来源、种子、原消费端split与原记录。sources保存生成请求/原生返回和教师协议，独立回放不依赖旧工程路径。

构造预期是受限语法及明确授权范围下的弱标签，不是人工gold、实际执行成功记录或生产安全验收。JEV与构造的冲突原样保留，消费者决定监督来源、mask、采样和阈值。整个操作模板固定在同一原split，不按随机文件名拆分；保持集只有4类操作模板，历史自然语料或预训练暴露不能排除。

该独立HF参考不并入默认44,761条Stage3主池，不改变主池原三分类或二分类概率。不扩大模型服务或上游来源的再分发授权，仅保留于私有仓库。

HF加载：`load_dataset(本目录, name="samples", split="unsplit")`；另有annotations、provenance配置，按id严格连接。
