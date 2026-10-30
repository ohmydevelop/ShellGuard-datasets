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
- config_name: reservations
  data_files:
  - {split: unsplit, path: reservations/*.jsonl.gz}
- config_name: engineering
  data_files:
  - {split: unsplit, path: engineering/*.jsonl.gz}
- config_name: bash_protocol_splits
  data_files:
  - {split: unsplit, path: bash_protocol_splits/*.jsonl.gz}
- config_name: bash_workload
  data_files:
  - {split: unsplit, path: bash_workload/*.jsonl.gz}
dataset_info:
- config_name: samples
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "text", "dtype": "string"}
  - {"name": "context_json", "dtype": "string"}
  - {"name": "source_groups", "list": "string"}
  - {"name": "source_splits", "list": "string"}
  - {"name": "primary_ids", "list": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: annotations
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "annotations_json", "dtype": "string"}
- config_name: provenance
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "source_json", "dtype": "string"}
- config_name: reservations
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "text_sha256", "dtype": "string"}
  - {"name": "source_sample_id", "dtype": "string"}
  - {"name": "source_split", "dtype": "string"}
  - {"name": "linked_ids", "list": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: engineering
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
- config_name: bash_protocol_splits
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "sample_id", "dtype": "string"}
  - {"name": "source_sample_id", "dtype": "string"}
  - {"name": "source_group_id", "dtype": "string"}
  - {"name": "protocol", "dtype": "string"}
  - {"name": "source_split", "dtype": "string"}
  - {"name": "labels_json", "dtype": "string"}
  - {"name": "usage", "dtype": "string"}
- config_name: bash_workload
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "sample_id", "dtype": "string"}
  - {"name": "text", "dtype": "string"}
  - {"name": "context_json", "dtype": "string"}
  - {"name": "bucket", "dtype": "string"}
  - {"name": "usage", "dtype": "string"}
---
# 分类参考样本

从活动工作树只读归集38,555条源记录，按完整text/context去重为21,989条参考输入；其中918条已存在主数据，21,071条尚未在主数据中。

该配置不是训练主池，不具备完整Jev概率，也不是人工gold；主Stage3的44,761条和100%概率覆盖保持原样。公开来源推导risk、工程合成标签及上游模型回归标签分开记录，不能把公开二元risk映射成三类Verdict或把未知Action补成否。

每个输入完整保留text/context_json，source_groups及source_splits保存全部原分组和冻结split；primary_ids连接已存在的Stage2/Stage3。annotations保存逐来源语义标签；provenance保存源行、原上下文与非编码字段。数字头索引已按冻结旧契约转成名称和true/false/null，Token ID/窗口/编码缓存不复制。重复输入保留所有来源和冲突标签，不能依据出现次数投票。

公开test、私有回归及已经参与选型的development/holdout继续保持原评测边界；后续训练不得随机拆分本配置或把这些样本作为新训练数据。工程fixture仅供工程检查。源路径和SHA在manifest中是证据，加载不依赖旧工作树。原始授权不因迁入私有仓库而扩大；不提供公开再分发授权。

HF独立目录以samples/annotations/provenance加载，按id连接；features.json提供明确字段类型。原活动工作树保留运行副本，退出任务并核验后再处理物理删除。

另从旧隔离候选扫描55,522行，保留尚无等价完整输入的142条无上下文投影。其命令文本可能已在带可信上下文的主数据中，但两者不等价，故保留为无标签隔离参考，不借用带上下文样本的风险标签。manifest保存选中的原行号，其他行已由主池/参考原文覆盖，不重复导出。

reservations视图完整保留旧隔离列表55,522行的文本SHA、原ID、原split及当前样本连接：Stage2 validation 13,788、test 13,454、Stage3 excluded 28,280。即使原文已在主数据中也保留这份轻量冻结关系，避免清理旧工作树后丢失评测保留边界；不重复复制原文，也不把隔离标记当成风险标签。

工程参考新增Bash/CMD/PowerShell各40条，共120条；仅用于原流水线工程检查，不是可靠风险标签或人工gold，也不计入21,989条分类参考输入和44,761条正式主池。原code字节、语言、runtime、可信上下文、分组和原split完整保留，源行完整JSON在source_json。

Bash研究交接新增两个独立视图：bash_protocol_splits保存原分类及补齐实验的实际冻结人口、分组和命名消费端目标（旧数字头/掩码转成语义名称和true/false/null，不当作原始教师输出）；bash_workload保存72条原性能测试输入与主数据连接，不带模型Token ID或长度缓存。以上不是新增训练样本或新盲测集；原655测试、新holdout及已观察回归边界继续保持，不按行随机重划。主Stage3仍44,761条且概率覆盖不变。

另有独立HF子配置[执行语义结构对照](semantic_contrasts/README.md)，保留3,072条构造原文、静态预期与JEV独立原生19任务回答。它不计入本页21,989条原分类参考或44,761条主池；构造预期属于受限语法弱监督，不能冒充人工金标或真实攻击评测。原消费端分组/split只在来源中保留，通用主表不写模型编码或最终训练标签。
