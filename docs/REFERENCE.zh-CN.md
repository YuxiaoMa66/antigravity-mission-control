# 完整参考

[English](REFERENCE.md) · [简体中文](REFERENCE.zh-CN.md)

## 命令表

| 命令 | 用途 |
|---|---|
| `doctor` | 验证 AGY 版本、headless 参数、登录后的模型访问和私有状态目录 |
| `models` | 发现当前精确模型 ID |
| `usage [--watch]` | 脱敏额度快照或实时终端视图 |
| `workspace` | 检查或单独授予精确工作区信任 |
| `approve` | 创建带签名、会过期的运行批准 |
| `select` | 为 A/B/C 阵容生成候选模型 |
| `run` | 执行前台或后台 worker |
| `status [job-id] [--limit N] [--state S ...]`、`wait`、`result` | 观察并收集任务 |
| `cancel` | 经确认的 TERM/KILL 取消流程 |
| `continue` | 续接一个精确记录的会话 |
| `prune --older-than DURATION [--yes]` | 删除早于指定时长且已结束的任务 |
| `skill` | 安装、更新、检查或可恢复卸载 Skill（`--host auto\|codex\|claude\|all`） |

## 收集任务

`agy-mc wait JOB_A JOB_B --timeout 15m` 为所有任务共用一个超时。单任务返回原有对象，多个不同 ID 返回按请求顺序排列的 `results` 和未完成 ID 列表 `pending`。有未完成任务时返回 2，先查看已经返回的结果，下次只等待剩余 ID。全部结束后，失败（3）优先于取消（4），成功或带警告完成返回 0。重复 ID 只收集一次。

回答位于 `payload.response`。正常完成时，AGY 的常规日志留在证据目录中的 `stderr.log` 和 `agy.log`（如有）。旧任务的 `result_path` 指向原始记录，`agy-mc result JOB --full` 可以读取包含旧版 stdout 的存档。日志和事件流可能包含敏感内容。

## 任务状态与退出码

| 状态 | 退出码 | 含义 |
|---|---:|---|
| `starting`、`running`、`canceling` | 2 | 尚未完成，需要继续观察 |
| `done`、`done_with_warnings` | 0 | provider 执行结束；是否验收仍由宿主 agent 决定 |
| `error`、`crashed`、`cancel_failed` | 3 | 基础设施或执行失败 |
| `canceled` | 4 | 调用方取消后已经确认进程退出 |

任务证据存放在目标仓库之外。结果会保留 provider 输出和诊断，可能包含敏感项目内容。

不带 `job-id` 的 `status` 会列出所有任务，可用 `--limit N`（保留最近启动的 N 个）和 `--state`（可重复，只保留指定状态）过滤。

`prune --older-than DURATION`（时长如 `12h` 或 `7d`，单位 `ms`/`s`/`m`/`h`/`d`）只删除状态为 `done`、`done_with_warnings`、`error`、`crashed`、`cancel_failed` 或 `canceled`，且 `finished_at` 早于截止时间的任务。未结束的任务、有存活 `pid` 或 `launcher_pid` 的任务，以及状态或 `finished_at` 未知、缺失或无法解析的任务都会被保留。不加 `--yes` 时是 dry run：只报告会删除什么，不会真正删除。

## 工作区串行保护

前台和后台 `accept-edits` 使用规范工作区 SHA-256 对应的非阻塞操作系统 `flock`。后台启动器会把锁文件描述符继承给 worker，worker 退出时自动释放。`plan` 任务不获取编辑锁。AGY 并不强制 `plan` 模式只读：真实的 plan worker 曾创建文件。因此 Mission Control 会在每次 `plan` 运行后对比 Git 快照，改动了工作区的运行会以退出码 5 失败，并列出改动的路径。非 Git 工作区没有快照，无法检查。

## 批准清单

`approve` 创建带本机 HMAC-SHA256 的 `agy-mc-approval.v1`，绑定策略、角色、精确模型、规范工作区、prompt SHA-256、AGY 模式、权限配置、非 high Gemini 例外、会话、写入范围和过期时间。最长有效期为 24 小时。

签名密钥位于 `${XDG_STATE_HOME:-~/.local/state}/antigravity-mission-control/approval.key`，权限为 `0600`。复制到另一台机器的清单无法通过验证。签名证明创建后的本地完整性，但不能证明真人确实授权，因此项目持久决策日志仍然是最终授权证据。

## 环境变量

| 变量 | 用途 |
|---|---|
| `AGY_MC_BIN` | 精确 AGY 可执行文件 |
| `AGY_MC_SETTINGS_PATH` | AGY 设置 JSON |
| `AGY_MC_STATE_ROOT` | Mission Control 状态根目录 |
| `AGY_MC_JOB_ROOT` | 任务证据目录 |
| `CODEX_HOME` | Skill 部署使用的 Codex 主目录 |
| `CLAUDE_CONFIG_DIR` | Skill 部署使用的 Claude Code 配置目录（默认 `~/.claude`） |
| `XDG_STATE_HOME` | 标准状态父目录 |
| `NO_COLOR` | 关闭 npm 终端颜色 |

旧的 `AGY_ORCHESTRATOR_BIN` 和 `AGY_ORCHESTRATOR_JOB_ROOT` 仅作为迁移兼容别名保留。

## 额度 Schema

`agy-mc-usage.v1` 返回 `status`、`source`、`fetched_at`、规范化 `groups` 和安全 `errors`。每个 bucket 包含 `id`、`name`、`window`、`remaining_fraction`、`remaining_percent`、`reset_time` 和 `disabled`。错误不会泄露 AGY 原始 stderr。

## 权限边界

精确工作区信任必须单独执行 `workspace --grant --trust-approved`。它拒绝文件系统根目录、用户主目录以及匹配的 `deny` 或 `ask` 规则。unrestricted 执行需要自己的批准配置，绝不会从 workspace trust 推导。

## 策略、续接与工作区证据

`policy [strict|balanced]` 无需调用 AGY 即可显示当前策略。新 `approve` 清单绑定策略；严格策略的新任务需要 `--three-rosters-presented`，balanced 仍需要 `--confirmed`、精确模型和单独的 unrestricted 授权。仅在用户选择轻量流程后使用 balanced。

纠错用 `approve --correction-of <job-id>`，普通范围内追问用 `--follow-up-of <job-id>`；两者保留父任务的分工、策略及会话。纠错沿已记录链递增，第三次被拒绝；普通追问保留计数。改变范围需要新的批准任务。确认参数是调用者的声明，不能证明人类真实批准；链计数不是全局调用预算。旧清单和布尔参数保留迁移兼容，未记录纠错计数。

运行只打印精简的事件流：有回答时只有 init 和 result 事件，否则每个步骤一行，工具输出只记长度。AGY 的完整事件流存为证据目录里的 `stream.jsonl`，后台结果用 `stdout_path` 指向它。运行在项目外保存私有 Git 前后快照、变更路径指纹及暂存/未暂存 diff 哈希，后台结果和前台 stderr 均提供证据路径。原始签名提示词保持完整，程序追加观测上下文并记录两个提示词哈希。证据缺失、超大文件及快照超时都会标明；被终止的任务可能缺少后快照。这些证据不构成逐文件沙箱、改动归属证明或自动验收。后台结果即使执行成功也保留 `acceptance: not_evaluated`。

`approve --owns PATH`（可重复，仅用于 `accept-edits`）声明 `--cwd` 内获批的写入范围。快照会额外记录该范围内被 Git 忽略的文件，按大小和修改时间比较，不含 `.git`、`__pycache__` 和 `node_modules`。worker 会收到这个范围，但它不是沙箱。纠错沿用原范围，普通追问默认继承，也可以传入新的范围。

任务会返回 `review` 验收卡，并保存为 `review.json`：`counts`、`files`（最多 40 个，其余计入 `files_omitted`）、`outside_owned`、`head_changed`、`limitations`，以及 `checks_observed`，即 AGY 记录的最近八条测试类命令、退出码和最后一行输出。管道或末尾的 `exit 0` 可能让失败的检查显示为退出码 0；最后一行写明失败时，`reports_failure` 为 true。

具体命令和证据限制见[审批流程](../references/approvals.md)及[任务生命周期](../references/job-lifecycle.md)。
