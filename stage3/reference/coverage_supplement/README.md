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
# 分类覆盖补充样本

DeepSeek生成的合成家族，JEV仅根据text和可信场景context独立返回原生三分类、16行为、二分类与证据充分性，共19任务。原choice/probabilities/confidence、实际模型和请求身份完整保留，不按阈值改成最终标签，不要求教师符合生成角色。机器银标，非人工金标。

data仅含id/text/context_json/group_id；annotations保存原始回答；provenance保存家族、变体、完整场景输入、源生成身份与静态语法事实。sources保留生成请求/返回及教师协议，不依赖实验工作目录。未执行任何样本。context.payload_text是合成场景明确提供的载荷内容，其摘要仅识别字节，不证明实际网络下载。长脚本可由模型的base_script和唯一锚点patch精确重建，教师看到的始终是完整最终输入。

本集未划分训练/评估，不并入冻结44,761条主池；已完整标注的新增输入可由消费端按证据与逐标签mask用于后续研究。相同家族/结构关联必须整体处理，不能只按随机路径拆分。结构去重是启发式，不保证语义等价或覆盖真实生产分布；不作为新真实攻击盲测或生产验收。来源、问题定义、未知和失败保留，不伪造概率或人工事实。

重点包括监听与客户端、可见载荷下载执行、2–8KiB工作流与局部变更。生成候选经过格式/语法/完整输入去重，不按教师风险或confidence挑样本。所有原始概率保留，部署阈值由使用方决定。

HF加载：`load_dataset(本目录, name="samples", split="unsplit")`；另有annotations和provenance同人口视图。保持私有，不扩大模型服务或来源的再分发授权。
