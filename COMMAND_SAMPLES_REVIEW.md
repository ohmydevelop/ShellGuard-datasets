# 全部已有命令样本归集独立审阅

本次有界归集审阅完成，未发现尚未解决的来源处置、最终四视图或概率保真阻断。公开集合为 **295,759 个去重 typed 输入**，本地集合为 **571 个输入**。归集通过不代表标签正确、来源独立、许可放行或可直接训练：`human_gold=false`、`training_ready=false`、`production_accepted=false`，来源独立性保持 `null`。

本线程只修改本文、`COMMAND_SAMPLES_REVIEW.json`、`scripts/verify_command_samples.py`、`scripts/command_sample_sources.py`。父线程独占导入器、数据、根验证/HF集成、README、acceptance与PLAN。本线程不修改这些文件，不运行真实归集、不生成样本、不请求教师或模型、不训练、不执行样本Shell、不读取当前history、不push。确认及保护人口只机械核对身份和封存关系，不展示正文、统计标签或重新划分。

## 工作计划与完成情况

1. 已完成：清点benchmark物化表、已登记工作树与原生观察类别，区分原始输入、消费产物、student输出、服务状态和个人来源。
2. 已完成：新增额外来源适配器。SQLite使用只读连接的`backup()`一致快照；Parquet分批投影；保留原typed输入、分组、split与原生观察。实际`collect`仅由父线程调用，本线程没有调用父入口。
3. 已完成：最终公开/本地四视图独立核验；470项来源处置核对；完整typed输入与context的旧池精确关联核对；概率原行回放。
4. 已完成：12项validator反例和8项adapter fixture通过，根报告去除逐来源明细及个人路径，仅保留聚合与摘要。最终四文件独立提交，不改父文件或旧数据。

适配器实际归集前已冻结，SHA为`b18758750e14b09ea2abaa8ab33b510213be62e41f92d09baf3c657962a7b869`。本轮结束时仍相同，没有在父归集运行期间修改。

## 最终集合与身份

| 核验项 | 公开集合 | ignored本地集合 |
| --- | ---: | ---: |
| 唯一typed输入 | 295,759 | 571 |
| annotations出现记录 | 435,965 | 0 |
| 输入来源关联 | 998,777 | 1,742 |
| 去重source_records | 547,073 | 4,134 |
| source_inventory条目 | 61,507 | 30 |

这些计数的分母不同，不能相加为独立样本或教师请求量。数据、注释和来源三个视图各有一行对应每个输入；源资料独立按内容SHA去重。个人输入及中立事件关系只保留在ignored集合，本报告不列个人路径、正文或标签分布。

公开最终manifest身份：`141a22ca7bb4eb5984cbc973c345e905844cd646aee8e7d3e8dc107c755a7358`。

本地最终manifest身份：`02b82453d222b71c6d35cf6eee41b070017df9d07ac1ec417f32433d5b1ba50a`。

## 来源覆盖

初盘为432份表类文件。补查benchmark的`.runtime`后，该目录38份表中4份属于第三方PyArrow依赖测试，不计入来源分母，但仍核对显式排除。最终为 **466份来源表 + 4份依赖排除 = 470项处置**，与公开/本地最终inventory逐项匹配，缺失处置为0。

| 范围 | 表类文件数 |
| --- | ---: |
| benchmark artifacts | 269 |
| benchmark data | 13 |
| benchmark runtime（不含4份依赖测试） | 34 |
| 其他已登记工作树 | 150 |
| 来源表合计 | 466 |

其中7个队列均登记`sqlite_backup_query_only`及一致快照身份。适配器使用`mode=ro`与`query_only`后执行`backup()`，包含WAL已提交内容，不以immutable主文件复制代替数据快照。初步清点的immutable连接仅查询schema，不用于证明数据覆盖。

17个服务状态SQLite明确排除，包括16个性能测试服务库及1个advisory服务库；另有2份传输历史表，不能混计为19个服务SQLite。2份编码缓存、模型矩阵、训练历史、student预测和无输入文件均有明确处置。夹带原始输入的student视图只提取输入及中立来源，不导入分数。只有sample_id/event_id/时间或student结果、没有原输入的事件文件，不被误报为丢失样本。

覆盖的材料类别包括旧对抗/混淆生成、覆盖与支持域队列、generic语义输入及真实argv、生产研究根及变体、原始教师请求/响应/失败、失败facts/native教师试验、完整发行包脚本及必要许可资料、工程fixture、已登记Bash/DAPT来源和既有运行快照。长或解析失败发行包脚本不按消费预算截断。个人和不明真实运行来源保守留在本地；没有重新采集当前history。

470项处置是本次指定现存工作树范围的结论，不外推到已删除工作树、未登记历史或互联网全部样本。部分旧manifest登记的历史路径已经不存在，保留原登记身份；不能据此证明原历史目录可以恢复。根JSON保留清点摘要和最终源清单绑定，不包含个人路径或逐样本图。

## 四视图与概率保真

可复用入口为`verify(base)`，只依赖发布目录内的普通文件，使用标准库与临时SQLite流式核验，不依赖旧工作树、Tokenizer或模型。检查内容包括：

- manifest规范身份、元数据SHA、四视图压缩/解压SHA、行数、唯一ID和连接人口；拒绝路径逃逸及symlink。
- 输入ID严格等于完整`canonical({input,context})`的SHA；真实`executable/argv`保留，不由consumer外层字符串猜回argv，不strip、不截断。
- provenance中的原group/split并集、封存来源标记、scope及未准入声明；未知来源独立性保持`null`。
- 注释与源资料的SHA引用、原生概率摘要、个人origin/observation/blob隔离；禁止Token ID、固定消费mask、student输出与凭证结构。
- 原始失败响应允许保持无效或非标准JSON字符串，不因解析失败改成负例或删除证据。

公开检查核对了 **61,629个不同的直接来源引用/概率摘要绑定**。另有 **199,811条概率观察出现记录**没有内嵌直接响应引用，本轮按保留的原文件与原行号独立回放17份来源，核对原文件SHA及概率、confidence、unknown内容摘要，全部一致。两类计数分母不同，不能相加当作独立教师调用数。

17源文件摘要集合SHA为`d2cca34fab532d0a84dcfd806c14d797bce44401fd36621696124732026c5c13`；回放绑定上述公开manifest。父线程另存的相同回放结果与本线程结果逐字段一致，没有新增教师请求。原行回放属于本次来源审阅附加证据；日后的`verify(base)`仍只依赖自包含发布目录。

这里验证原结构中的概率字段及null/unknown保真，不评估教师语义正确率，不把自报confidence当原生概率，不补缺类为0，不把条件区间改成原JEV分布，也不将固定消费mask作为原生观察。

## 旧池关联与保护边界

独立流式核对当前仓库五个旧通用池的14份输入文件，共机械哈希280,983行。只比较完整typed输入及context，不读取其annotations，不用旧source-ID alias推断同文。最终229,273个公开输入与旧池精确匹配，66,486个没有相同typed+context，`existing_dataset_ids`不符为0。

旧输入解压内容摘要集合SHA为`29420f9e0682b1a70554bb9e0971c806ccd08ac741a7ad80acb3f70fed38ed67`。66,486不是独立来源或可训练金标数量。父发现的588输入/1,188旧别名关系已从精确链接字段剔除，旧ID仍保留在provenance。旧六份主manifest逐字节SHA未变；原split和曝光/保护身份没有改成新盲测。

## 初始问题及修复证据

初稿SHA`23d44aec6e77d6f5cd9cd90fa8aabcd9edf1fa547119141ccf8ecd5e967c5295`曾将公开/私有同文去重后的origin/blob混合公开。已用临时SQLite与自编占位符复现，无真实个人正文。父修订为origin、observation、blob来源隔离；最终四视图与反例另验通过，不抹掉初稿失败。

初稿还缺SQLite、Parquet、部分工作树及原生观察；432表初盘漏查runtime；旧外部`quality_action_mask`文件无输入、属于消费产物。父已补来源、只保留无输入事件的本地中立关系，删除旧质量mask的源资料关联并登记`consumer_quality_mask_excluded`；最终禁字段检查与470项处置核对通过。这些修复不改变原始风险/原观察、旧split或训练准入。

审阅工具本身的两处纠正也保留：来源计数曾把2个传输日志混入服务SQLite计数，最终已明确为17与2；精确链接辅助函数首调用因相对base触发`path_escape`，入口resolve后完成实际核对。这两项不作为数据失败或模型收益。

## 测试和父回执

12项validator fixture通过：四视图、scope隔离、非有限context、输入SHA篡改、原生概率篡改、质量mask、凭证header、student输出、私有origin混入、封存关系、压缩SHA及原始无效失败响应。8项adapter fixture通过：WAL一致备份、原始输入投影、typed/context/group/split、私有输入与原生观察、消费缓存/header排除、实际Parquet分批投影、无输入处置。均使用临时自编材料，不运行真实归集入口。

父线程最终根verify、HF与模型仓跨库校验均报告退出0。本线程只读核对其日志及HF结果，SHA记入JSON，没有重复执行父检查。HF四配置根/子目录逐行相等，默认仍为原stage3。个人集合的Git ignore已核对；源资料不导入student输出。未重跑655或其他封存模型人口，未调用模型、教师、分词器或训练。

复验命令：

```bash
python3 scripts/verify_command_samples.py --base stage3/reference/command_samples
python3 scripts/verify_command_samples.py --self-test
# adapter fixture需要现有PyArrow环境；verify(base)本身不依赖它。
/home/a/Works/ShellGuard-deployment-benchmark/.runtime/semantic-hf-env/bin/python scripts/verify_command_samples.py --adapter-self-test
```

本轮没有未决实质归集问题。数据仍为reference，不通过本审阅自动成为训练集、gold或生产验收证据；后续消费必须继续尊重原封存边界、来源依赖、教师失败与未知、许可及既有质量门槛。
