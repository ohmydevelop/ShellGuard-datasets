# 工作台设计依据与取舍

本工作台服务于一个明确流程：理解数据分布，找到值得检查的命令，专注判断，再把人工确认结果导出为可训练金标。数据仍是独立、模型无关的HF数据；浏览索引和界面不改变原始样本。

## 官方产品调研

| 产品 | 调研观察 | 本项目采用 |
| --- | --- | --- |
| [Linear界面设计](https://linear.app/now/behind-the-latest-design-refresh) | 降低侧栏、边框和装饰的存在感，统一页面层级与工具位置 | 温和中性色、克制强调色、紧凑导航、固定操作位置；代码与人工判断占主位 |
| [Argilla标注工作流](https://docs.argilla.io/latest/how_to_guides/annotate/) | 单条聚焦、草稿/提交状态、可展开指南和快捷键 | 原文与标注双栏；草稿保存、下一条、可选模型参考；所有行为默认未判定 |
| [Label Studio数据管理](https://docs.humansignal.com/guide/manage_data)及[快捷键](https://docs.humansignal.com/guide/hotkeys) | 搜索/筛选/排序决定后续标注队列，键盘减少重复操作 | 服务端检索分页、过滤后连续审阅、明确键盘提示；不做批量一键确认金标 |
| [LangSmith审阅队列](https://docs.langchain.com/langsmith/annotation-queues) | 集中式单条审阅、说明与审阅进度，支持隐藏已有反馈 | 模型参考默认折叠、理由与署名、独立人工状态；用修订检查避免两个窗口覆盖 |
| [HF Dataset Viewer](https://huggingface.co/docs/dataset-viewer/en/index) | 预计算索引/统计，经API分批返回数据 | 查询走SQLite索引，详情与大JSON按需读取；浏览器不下载25万行或整份压缩语料 |

以上是交互原则的适配，不复制完整产品功能。首版保持三个入口：数据概览、样本浏览、金标工作台；不加入多租户、项目审批、模型训练、自动裁决或云端托管。

## 数据与人工判断

机器回答原样展示，模型选择、概率、confidence及协议分别保留。概览按回答统计，明确分母；多轮不同答案不自动投票，也不挑最高置信度。浏览优先级仅影响队列顺序，不改变标签。

人工风险选择为Benign/Suspicious/Malicious，行为为是/否/未判定。原生unknown或未审阅行为保持null。确认风险金标需要人工选择、理由及署名；行为只有明确确认的字段进入gold_fields，未确认行为不自动成为负例。模型参考是否呈现进入审阅记录（包括从展示模型选项的列表打开），不声称正式盲审。

原始stage2/stage3只读。新增命令与人工修订写入gold/events.jsonl，保留稳定ID、输入SHA、分组、时间与修订号；SQLite为可重建投影。导出只取当前明确确认的标注，保留来源split和group_id，不自动划分训练评估，也不把机器标注升级为gold。

## 性能与可达性

原生ES模块与系统字体，不依赖第三方CDN。服务端分页、短摘要、搜索防抖与过期请求取消，避免巨大DOM；大模型回答/来源/CST按需展开。过渡只使用短时opacity/transform，并尊重prefers-reduced-motion。表单、选项、快捷键均可通过键盘操作，颜色之外提供状态文字。

默认仅监听127.0.0.1，同源写入和会话令牌保护。命令永远以文本展示，无执行入口。界面没有数据外传或在线模型调用。
