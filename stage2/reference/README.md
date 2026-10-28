---
license: cc-by-sa-3.0
configs:
- config_name: samples
  data_files:
  - {split: validation, path: data/*.jsonl.gz}
  default: true
dataset_info:
- config_name: samples
  features:
  - {"name": "id", "dtype": "string"}
  - {"name": "text", "dtype": "string"}
  - {"name": "group_id", "dtype": "string"}
  - {"name": "source_split", "dtype": "string"}
  - {"name": "usage", "dtype": "string"}
---
# 通用保留评测参考

原Wikitext-2验证集3,760行，仅用于原通用保持评测，不混入Shell Stage2训练主池。保留源validation身份、空白行和重复原文；相同文本共享group_id。原始来源revision、URL、SHA及CC BY-SA 3.0/GFDL许可记录在manifest.json，授权限制继续适用。只保存通用原文，无Tokenizer、Token ID或模型切窗。旧preflight问题只涉及编码边界，前后源Parquet SHA一致，不复制两份相同原文。
