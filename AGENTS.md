# ShellGuard数据集仓库

- 本仓库维护最终Stage2、完整Stage3、独立reference及用户人工构建的gold；目录为stage2/stage3，不新建版本目录、归档、退役任务、旧训练视图或生成缓存。
- 所有维护说明使用中文；字段标识符、原始模型/协议标识、法律及来源证据原文保留。禁止执行任何语料Shell。
- Stage2主表id/text/group_id，原split不变；可选CST语法和来源按ID连接。Stage3主表id/text/context/group_id；原始教师回答、概率、confidence、实际模型、协议、失败及来源分别保存在配套视图。
- 保持全部44761条Stage3输入、分组及完整17任务Jev概率；原生unknown、历史客户端null、失败不能变负例。confidence不替换为最大概率，二元协议不补unknown=0，不伪造概率。
- 使用者决定阈值、最终标签、软目标、mask、权重、采样和划分。数据生产不按0.85等置信门槛裁决，不挑最高分教师，不按解析成功或模板数量删原文。
- 数据不绑定模型/Tokenizer，不写入Token ID、attention mask、数字头索引、编码缓存或固定长度，不静默截断。Stage3未划分，不随机拆相关家族。
- 原始来源路径/快照和历史评估身份只作证据，不恢复旧目录或历史Git来运行验证；如沿用原评估，应维护其冻结边界。模型及其他工作树不属于本仓库。
- 保持私有；不扩大原始许可或再分发范围。完整概率不代表人工正确率100%，机器标注不宣称人工gold或安全性能。
- 大文件用Git LFS。修改后运行python3 scripts/verify.py；Stage2内容或布局变更追加--deep-stage2；HF加载契约变更运行scripts/check_loading.py。回执acceptance.json记录当前文件SHA与实际验证，不引用已删除旧文件。

- workbench为本地只读数据浏览和人工标注平台；运行查询索引workbench/.local可重建。gold/events.jsonl是不可随意删除的人工事实，原始stage2/stage3不回写。人工金标必须显式确认；未审阅行为保持null，不预填机器答案。

- stage2/reference仅保留通用保持评测原文；stage3/reference保留外部弱标签、原test和工程样本。不能混入默认主池或冒充完整Jev概率/人工gold；原split和分组继续作为冻结边界。归集不删除活动工作树的运行副本。

- stage3/reference/engineering保留三语言各40条原流水线工程fixture；只作工程回归，不作为真实风险监督或人工gold，不计入正式主池。

- Bash交接的bash_protocol_splits是原实际消费端划分/命名目标，不能冒充原始教师或新增样本；bash_workload仅性能输入。原655与新holdout均已观察，保持冻结边界，不重复模型推理或重划后称盲测。
