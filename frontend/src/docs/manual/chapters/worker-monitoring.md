# Worker 与任务监控

平台中的 AI 生成、知识库处理、App 自动化和定时任务都依赖 Celery 异步执行。任务长期显示“排队中”，通常不是前端问题，而是队列没有 Worker 消费。

## 1. 队列划分

| 队列 | 主要任务 | 启动方式 |
| --- | --- | --- |
| `ai_tasks` | AI 用例生成、需求理解、知识库入库、AI 助手后台任务 | `worker -Q ai_tasks` |
| `app_tasks` | App 单用例回放、App 套件执行 | `worker -Q app_tasks` |
| 默认/其他队列 | 按项目 Celery 路由配置 | 查看任务所属队列 |

当前开源版建议至少启动 `ai_tasks`；使用 App 自动化时再启动 `app_tasks`。

## 2. 启动 Worker

在 `backend/` 目录分别运行：

```bash
uv run celery -A app.tasks.celery_app worker -Q ai_tasks --loglevel=info
```

```bash
uv run celery -A app.tasks.celery_app worker -Q app_tasks --loglevel=info
```

启动成功后，日志中应出现：

- Celery 版本和 transport 信息
- 已连接的 Redis broker
- `celery@<hostname> ready`
- 已注册的任务列表
- 收到任务时的 `Task ... received`、`succeeded` 等日志

### 2.1 同一队列可以有多个 Worker

多个 Worker 可以提升并发能力，但每个 Worker 必须监听正确队列。只启动 `ai_tasks` 不会消费 `app_tasks`。

### 2.2 Beat 只能启动一个

定时任务由 Beat 派发：

```bash
uv run celery -A app.tasks.celery_app beat --loglevel=info
```

同一套 Redis/数据库环境只能运行一个 Beat 实例。多个 Beat 会重复派发定时任务。

## 3. 任务监控中心

### 3.1 Worker 节点监控

进入 **任务监控中心 → Worker 节点监控**：

- 查看 Worker 是否在线
- 查看各队列积压
- 查看 Worker 消费能力
- 发现“有积压但无 Worker”的危险状态

页面数据来自 Celery inspect 和 Redis 队列长度。Redis 连接失败时，监控可能降级显示无 Worker。

### 3.2 Agent 任务监控

查看 AI 任务的状态、类型、创建时间、耗时和错误信息。适合排查：

- 需求理解/用例生成是否完成
- 知识库入库是否卡住
- 任务失败的具体原因
- 任务长时间执行是否仍存活

### 3.3 用例执行监控

查看测试执行任务和最近状态。对于 App 任务，可结合执行记录查看逐条用例结果。

### 3.4 定时任务

查看定时任务配置、最近派发时间和执行结果。需要 Beat 正常运行；仅有 Worker 不会自动触发定时任务。

## 4. “一直排队中”的排查顺序

按以下顺序逐项确认：

1. **任务属于哪个队列**：AI 任务还是 App 任务？
2. **对应 Worker 是否运行**：终端是否还开着，是否异常退出？
3. **Worker 是否监听正确队列**：`-Q ai_tasks` / `-Q app_tasks`。
4. **Redis 是否可达**：broker 连接失败时任务无法被消费。
5. **队列是否积压**：监控页是否显示 backlog。
6. **Worker 是否卡死**：日志是否停在某个任务，进程 CPU/内存是否异常。
7. **任务是否已取消但状态未收尾**：查看任务维护日志或重新触发。
8. **App 任务还要检查 Agent/设备**：Worker 消费后如果设备离线，任务会失败而不是继续排队。

### 4.1 快速判断

| 现象 | 更可能的原因 |
| --- | --- |
| AI 任务排队、App 任务能跑 | `ai_tasks` 无 Worker |
| App 套件排队、AI 任务能跑 | `app_tasks` 无 Worker |
| 所有任务都排队 | Redis 不可达、Celery 配置错误或 Worker 全部退出 |
| 有 Worker 但队列仍增长 | Worker 消费能力不足、任务阻塞或并发配置过低 |
| 定时任务不触发 | Beat 未启动或多实例冲突 |
| Worker 在线但任务立即失败 | 业务错误、模型配置、设备离线或代码异常 |

## 5. 日志与诊断

重点查看：

- Worker 终端日志
- 后端 `uvicorn` 日志
- AppGateway 日志
- Redis 连接状态
- 数据库连接状态
- 前端浏览器 Network/Console

常见命令：

```bash
# 查看 Celery 已注册任务
uv run celery -A app.tasks.celery_app inspect registered

# 查看活跃任务
uv run celery -A app.tasks.celery_app inspect active

# 查看已配置队列
uv run celery -A app.tasks.celery_app inspect active_queues
```

如果 `inspect` 无响应，通常说明 Worker 未启动、网络不通或 Worker 卡死。

## 6. 任务卡住后的处理

1. 先保留日志和现场，不要直接删除任务记录。
2. 判断是排队、执行中还是收尾失败。
3. 对可安全重试的任务重新提交。
4. 对长时间运行任务执行取消，等待协作式取消完成。
5. 必要时重启对应 Worker，但注意正在执行的任务会中断。
6. 检查数据库中的任务状态是否与 Celery 实际状态一致。

App 套件取消采用协作式机制，会向 Agent 发送中止指令并等待设备侧停止，避免硬中断留下设备锁。

## 7. 部署建议

- 使用进程管理器或容器编排托管 Worker，异常退出后自动拉起。
- 为 Worker 配置合理的并发和超时。
- 监控 Redis 内存和队列长度。
- Beat 单独部署且保持单实例。
- App Worker 与 AI Worker 分开，避免长任务互相阻塞。
- 定期清理过期任务结果和临时文件。

## 8. 常见问题

| 问题 | 处理 |
| --- | --- |
| `No module named app` | 是否在 `backend/` 目录启动，虚拟环境是否正确 |
| Redis 连接拒绝 | Redis 未启动、端口错误或认证配置不一致 |
| Worker 收不到任务 | 队列名不一致、broker 地址不一致、任务路由错误 |
| 定时任务重复执行 | 启动了多个 Beat |
| 任务状态永久执行中 | Worker 崩溃、任务异常退出或收尾逻辑失败 |
| 监控页无数据 | Celery inspect 超时或 Redis 不可用 |
