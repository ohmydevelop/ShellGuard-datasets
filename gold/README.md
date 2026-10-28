---
{
  "license": "other",
  "configs": [
    {
      "config_name": "gold",
      "default": true,
      "data_files": [
        {
          "split": "unsplit",
          "path": "data/annotations.jsonl"
        }
      ]
    }
  ],
  "dataset_info": [
    {
      "config_name": "gold",
      "features": [
        {
          "name": "id",
          "dtype": "string"
        },
        {
          "name": "stage",
          "dtype": "string"
        },
        {
          "name": "source_split",
          "dtype": "string"
        },
        {
          "name": "text",
          "dtype": "string"
        },
        {
          "name": "group_id",
          "dtype": "string"
        },
        {
          "name": "input_sha256",
          "dtype": "string"
        },
        {
          "name": "reviewer",
          "dtype": "string"
        },
        {
          "name": "rationale",
          "dtype": "string"
        },
        {
          "name": "reviewed_at",
          "dtype": "string"
        },
        {
          "name": "context",
          "struct": [
            {
              "name": "authorization",
              "struct": [
                {
                  "name": "operations",
                  "list": "string"
                },
                {
                  "name": "resource_scope",
                  "dtype": "string"
                },
                {
                  "name": "state",
                  "dtype": "string"
                }
              ]
            },
            {
              "name": "process",
              "struct": [
                {
                  "name": "executable",
                  "dtype": "string"
                },
                {
                  "name": "parent_executable",
                  "dtype": "string"
                },
                {
                  "name": "parent_cmdline",
                  "dtype": "string"
                },
                {
                  "name": "network_application_ancestor",
                  "dtype": "bool"
                }
              ]
            }
          ]
        },
        {
          "name": "labels",
          "struct": [
            {
              "name": "verdict",
              "dtype": "string"
            },
            {
              "name": "actions",
              "struct": [
                {
                  "name": "execute_interpreter",
                  "dtype": "bool"
                },
                {
                  "name": "download_execute",
                  "dtype": "bool"
                },
                {
                  "name": "dynamic_execution",
                  "dtype": "bool"
                },
                {
                  "name": "network_fetch",
                  "dtype": "bool"
                },
                {
                  "name": "network_upload",
                  "dtype": "bool"
                },
                {
                  "name": "network_connect",
                  "dtype": "bool"
                },
                {
                  "name": "network_listen",
                  "dtype": "bool"
                },
                {
                  "name": "file_read",
                  "dtype": "bool"
                },
                {
                  "name": "file_write",
                  "dtype": "bool"
                },
                {
                  "name": "file_delete",
                  "dtype": "bool"
                },
                {
                  "name": "file_permission_change",
                  "dtype": "bool"
                },
                {
                  "name": "system_probe",
                  "dtype": "bool"
                },
                {
                  "name": "process_control",
                  "dtype": "bool"
                },
                {
                  "name": "service_control",
                  "dtype": "bool"
                },
                {
                  "name": "privilege_change",
                  "dtype": "bool"
                },
                {
                  "name": "data_archive",
                  "dtype": "bool"
                }
              ]
            }
          ]
        },
        {
          "name": "gold_fields",
          "list": "string"
        },
        {
          "name": "revision",
          "dtype": "int64"
        },
        {
          "name": "model_reference_viewed",
          "dtype": "bool"
        }
      ]
    }
  ]
}
---
# 人工金标

人工工作台的数据独立于原始stage2/stage3保存。

- events.jsonl：追加式人工事件账本，包含新建命令、草稿、复核与确认修订；是人工作业事实，不是可重建缓存。请备份或提交保存，不要当运行索引删除。
- data/annotations.jsonl：用户点击导出时生成的当前已确认金标HF快照；未确认记录不导出，未判定行为为null，gold_fields明确人工确认范围。

尚无人工标注时不会生成假金标或示例记录。审阅者为本地署名，不是企业身份认证。来源split和group_id保留，使用者自行维护训练/评估边界。

首次人工确认并导出后才会生成data/annotations.jsonl；此前目录没有金标行，不应作为已发布金标加载。导出后可用load_dataset("gold", streaming=True)["unsplit"]读取。

事件账本和导出数据随规模增长使用Git LFS保存；克隆后须拉取LFS实物。不要在两个独立克隆中直接拼接事件日志，工作台面向同一主机的本地人工工作流。
