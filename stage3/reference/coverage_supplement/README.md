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

## 静态质量事实

来源视图的 `static_facts.embedded_audit` 保存与输入SHA绑定的中立技术事实：Python3及JavaScript中可静态确定的解释器片段只作语法编译，未执行样本。动态输入、外部程序、未实现语言及模块模式分别保留未验证状态。Bash外壳语法通过不代表内嵌代码、可达性或运行依赖均已验证。

当前发现5条嵌入片段语法问题，涉及3个源家族。2028条输入和全部19任务原生概率均保留；是否暂缓相关家族或设置训练mask由消费方决定，本数据集不将这些样本改标为正常，也不包含固定训练裁决。审计程序、编译器版本与协议在sources中，加载无需实验工作目录。
