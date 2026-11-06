# 全部已有命令样本归集独立审阅

本轮只新增本文、COMMAND_SAMPLES_REVIEW.json、scripts/verify_command_samples.py。父线程独占导入器、schema、verify/HF/README/acceptance/PLAN；本线程先只读清点，再按最终schema独立核验，不修改父文件、旧数据或服务，不push。

只归集已经物化的材料，不生成、教师、模型、分词、训练或执行输入。确认/保护人口只允许程序机械保持身份，不展示正文、不统计其标签、不改split或重划。个人history与真实宿主日志仅到ignored local_workstation，不读当前用户history补采、不提交。

## 工作步骤

1. 元数据清点benchmark物化表、JSON观察/来源、SQLite及已登记其他工作树来源，逐项对照datasets现有manifest；不从源代码执行生成器来“恢复”样本。
2. 列出必须覆盖的来源类别与遗漏风险；模型专用Token ID/特征/训练缓存/逐条student预测/服务凭证明确排除，输入夹在这些文件中的情况需区别处理。
3. 父schema/导出出现后，独立验证data/annotations/provenance/source_records及逐文件coverage/disposition、SHA与普通文件自包含性；既有样本/概率/封存身份不变，未知和失败不冒充gold或负例。
4. 只提交独占三文件；根verify、HF加载和acceptance由父线程负责，不并发修改或伪造其执行回执。

## 初步来源清点

benchmark的artifacts基础清点为268个JSONL/JSONL.GZ/SQLite/CSV/TSV类文件；补入1个已物化Parquet后，本次独立清点共269个表类文件，另有大量JSON教师观察/生成响应。该数字是文件数，混有重复视图和预测，不能作新增样本量。不恢复已删除工作树或Git历史。

补查benchmark独立data目录还有13个物化表，所以本轮该工程总计282个，连同其他目录150个，共432个文件条目。增加来自盘点范围补全，不是生成了新样本。

其他目录的物化表计数：主仓.runtime 8、bash-scratch 135、tokenizer-study 0、dapt-pilot 6、dapt-validation 1。合计419个表文件仅做路径/大小/初步用途登记，未读取样本正文或标签；模型目录、环境依赖、编译目标目录不纳入语料盘点。

主仓8个表中，4个scheduled-task-scan预测/CSV属于真实宿主输入，需提取输入到ignored本地集合；2个训练metrics和2个SSH/恢复日志应排除，不能因存在JSONL便纳入样本。bash-scratch 135个表包含40个缓存/训练历史和15个逐条student预测候选，仍需检查其输入是否已由原始来源覆盖，不能直接把整文件当标注导入。

现有reference manifest登记17条来源关系，其中5个modern-encoders旧路径已不存在。它们已有reference登记，不能据此宣称数据丢失，后续必须核验现存来源视图或快照；其他12个原路径当前存在。各路径/登记SHA及存在状态记录于JSON，未打开这些来源的保护正文或标签。

已有manifest登记主Stage3、reference、coverage_supplement及semantic_contrasts，不能据此假定后续benchmark生成/教师材料都已归集。

| 来源类别 | 不能漏的内容与边界 |
| --- | --- |
| 旧对抗/覆盖生成 | adversarial各轮、inert 21000/obfuscation 6000等候选、早期修订、未入选/拒绝项、原生成请求响应和失败；按完整输入去重但保留全部出处 |
| 覆盖/支持域 | queue中已物化但未导出的case、完整原生观察、原split；不能只取最终HF/consumer或仅成功标签 |
| 语义修复 | generic输入、真实exec_argv与旧consumer关系、原JEV观察及失败；mask派生不覆盖原概率；确认/保护关系机械封存 |
| 生产研究候选 | 已接受144、seed24/roots72/long48、各父根/shard、位置根与视图、两次失败facts、native probe及96原生观察；原生区间不冒充原JEV分布 |
| 发行包脚本 | r0/r1/r2来源与候选/审阅关系；仅inventory元数据的超长/失败项不能计完整原文。若另采当前宿主原文，须单列当前采集身份，不能伪装旧r2已物化快照 |
| 工程/演示输入 | 运行证据中的实际输入、静态fixture、CLI示例，与训练监督分开；只有SHA/分数的记录不凭空生成原文 |
| 个人/真实宿主 | history-scan、runtime-guard/local-exec、production-workflow及本地观察中的输入只留ignored本地；其中student分数不导入通用标注 |
| 其他工作树 | 已登记Bash弱标签、原test/holdout/消费划分、DAPT与tokenizer语料来源需对照既有归集清单；目录副本数不等于新增输入数 |

## 初步风险

- 仅扫描JSONL会漏掉SQLite中的未导出case及JSON嵌套的原生成/教师材料；仅扫描最新修订会丢旧观察和失败。
- 已只读查询7个队列的表结构，无数据行查询：原输入分别可能在cases.input、candidates.row，生成/教师观察可能在result及generation_history。4个队列存在WAL文件；不能仅复制/哈希主.sqlite当作完整、事务一致的来源快照。本次immutable连接只用于结构清点，不用它断言WAL中的数据覆盖情况。
- 仅按渲染text去重会丢真实executable/argv/context边界；同一输入多个来源/split/group/教师必须保持多条关联，不能任取一条。
- 数据与已有主池重合不等于来源观察已完整保存。弱标签、原生概率、消费mask、student预测需要按来源性质保留或排除。
- 封存身份必须随全部来源关联传播；不能因同文又出现普通train来源就丢掉原确认/保护关系，不展示或汇总确认标签。
- 真实宿主输入可能夹在预测/事件文件；不能整文件提交，也不能因排除预测而静默丢掉本地输入。
- 原请求/响应保留范围必须与凭证/路由/服务状态分开；不能整目录复制API状态、review queue或service-token。

## 最终schema核验待办

按父线程已说明的schema，后续验证独立samples/annotations/provenance/source_records四配置：完整typed输入与context_json构成ID；多group/split/旧dataset ID关联不丢；annotations_json不把消费mask或student预测冒充教师；source_json和原记录SHA可追溯；原请求/响应/协议/许可blob普通文件自包含且无凭证/Token ID缓存。

发行包原长/失败项的完整原文由父导入器另行归集时，核验当前读取身份、原inventory关系与必要原始字节，不按8192或语法成功裁剪。确认/保护人口只做机械ID/摘要/封存关系保持，不在根报告显示原文或标签分布；本地个人集合必须处于ignored路径。

当前里程碑：独立只读来源清点完成，状态`inventory_complete_export_review_pending`。最终schema与导出尚未出现，validator只提供`--inventory-only`并在默认完整验证路径明确失败，未宣称coverage完整、主池扩充或训练准入。父文件、既有数据、当前history、活动worktree/服务均未改动；后续在这三个独占文件内补最终核验。

## 导入器初稿读审发现（修订后需另验，不能倒改历史）

初稿SHA `23d44aec6e77d6f5cd9cd90fa8aabcd9edf1fa547119141ccf8ecd5e967c5295` 中，private合并使用AND，使私有来源与公开来源相同输入去重后private=0，导出却仍汇集两者全部origins；blobs同样会公开私有origin链接。已用临时SQLite、自编静态占位符复现sample private=0、origin_links=2、blob private=0，没有读取个人记录或执行输入。应按来源隔离个人记录，或保守保持私有，不能靠公开同文解除个人出处/观察边界。

同一初稿扫描只覆盖JSONL及部分teacher/native JSON，未覆盖SQLite、Parquet、其他工作树，且按目录名条件跳过strict observations和facts原响应；已先报告。父导入器正在修订，本报告不把初稿范围当最终交付，不并发修改父代码。最终验证须用修订后的实际schema/导出另行证明这些边界与覆盖。
