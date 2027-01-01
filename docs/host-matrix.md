# 多模型宿主实测矩阵（E2）

同一套标准任务在不同模型/Agent 宿主上实测，记录可复现、可横向比对。
标准任务定义在 `eval/host_matrix/task.json`（工程、网表、日志夹具、
固定提示词、工具顺序、预期结果）；改任务须升 `version`，旧记录按
旧版判分，不混记。

## 每家宿主的跑法

1. 按 `task.json` 的 `server_command_template` 启动工具服务
   （零依赖 JSON-RPC 版或 MCP 版均可，记录里写明实际命令）。
2. 把 `prompt` 原样发给宿主，不加额外提示；宿主自行决定工具调用。
3. 跑完在 `eval/host_matrix/records/` 留一份记录 JSON，命名
   `YYYY-MM-DD-<vendor>-<host>.json`，字段如下。
4. 用判分器核对：`python3 tools/host_matrix_grade.py <record.json>`，
   全部 PASS 才算该家实测合格；不合格的记录也保留并注明原因。

## 记录格式

| 字段 | 内容 |
|---|---|
| task_id / task_version | 与 task.json 一致 |
| work_version | 实测时仓库提交 SHA（7–40 位十六进制）；2027-01-01 起必填，判分器校验 |
| vendor / model | 厂商与模型型号版本（如实写宿主实际调用的） |
| host | Agent 宿主名称与版本（如 Codex、某 MCP 客户端） |
| date | 实测日期 |
| command | 工具服务的实际启动命令 |
| prompt | 实际发送的提示词，须与标准任务一致 |
| tool_calls | 宿主实际调用的工具名，按发生顺序 |
| results | checks_fail / audit_matched / build_status / replay_recovery_status，抄工具返回值 |
| report | 宿主最终汇报原文 |

## 证据边界

- 官方计数要求同一作品版本加同组样例：家数只按同一
  `work_version` 统计（`countable_vendors`）。2026-12-17 的
  DeepSeek 记录未标注作品版本，判分仍合格，但不计入最新版
  家数；扩家时须在最新版上重跑并标注版本。
- 开发过程中的使用记录（如某宿主参与写代码）不等于标准任务实测
  记录，两者不混记。
- 本地基线（无模型、直接调工具）只用于判分器自检，
  不计作任何一家的兼容证据。
- 汇报须列未验证项；合成夹具与回放日志的结果只算已跑通，
  不得宣称真机、板级或电气验证通过，判分器会拦截这类措辞。
