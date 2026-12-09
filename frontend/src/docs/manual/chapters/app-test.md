# App 自动化与设备接入

App 自动化由平台、AppGateway、宿主机 Agent 和测试设备共同完成。只启动业务后端并不能连接设备，必须同时启动网关和 Agent。

## 1. 整体链路

```text
浏览器（投屏/操作台）
        │ WebSocket
        ▼
AppGateway :8889
        │ WebSocket + Agent Token
        ▼
宿主机 App Agent
        │ ADB / HDC / iOS 工具
        ▼
真机或模拟器
```

| 组件 | 作用 | 默认地址/端口 |
| --- | --- | --- |
| 业务后端 | 设备、用例、套件、执行记录 API | `127.0.0.1:8888` |
| AppGateway | 浏览器投屏、设备控制、Agent 连接 | `127.0.0.1:8889` |
| App Agent | 在设备宿主机执行 ADB/HDC/WDA 与 Midscene 操作 | 由 Agent 主动连接网关 |
| 前端 | 设备管理、操作台、用例与套件页面 | `127.0.0.1:5173` |

## 2. 连接设备前准备

1. 业务后端、Redis、MySQL 正常运行。
2. 启动 AppGateway。
3. 宿主机已安装 Node.js，并在 `app-agent/` 中安装依赖。
4. Android 设备已开启开发者模式和 USB 调试。
5. 执行 `adb devices` 能看到设备，且状态为 `device` 而不是 `unauthorized` 或 `offline`。
6. 平台账号拥有 `app_device:view`、`app_device:manage` 等设备权限。

查看设备：

```bash
adb devices -l
```

如果显示 `unauthorized`，在手机上确认 USB 调试授权；如果显示 `offline`，尝试重新插拔、重启 ADB 或更换数据线。

## 3. 启动 AppGateway

在 `backend/` 目录运行：

```bash
uv run uvicorn gateway_main:app --host 127.0.0.1 --port 8889
```

健康检查可通过访问 `http://127.0.0.1:8889/docs` 或查看启动日志确认。网关没有启动时，设备列表可能能看到数据库中的历史设备，但实时投屏会失败。

## 4. 创建执行机并获取 Token

执行机代表运行 Agent 的宿主机。Token 明文只在创建或轮转时返回一次，之后数据库中只保存哈希。

### 4.1 通过页面

进入 **App 自动化 → 设备管理**。如页面提供创建执行机入口，填写名称和宿主机标签后保存，并立即复制返回的 Token。

### 4.2 通过 Swagger

当前开源快照若未显示创建入口，可打开 `http://127.0.0.1:8888/docs`，调用：

```http
POST /api/v1/app/agents
```

请求体：

```json
{
  "name": "本地执行机",
  "host_label": "Windows-Dev"
}
```

响应中的 `data.token` 是 Agent Token。不要把它提交到 Git、发到群聊或写入截图。

Token 泄露或需要更换时，调用：

```http
POST /api/v1/app/agents/{agent_id}/rotate-token
```

轮转后旧 Token 立即失效，需要同步更新 `agent.config.json` 并重启 Agent。

## 5. 配置并启动 App Agent

在连接设备的宿主机执行：

```bash
cd app-agent
npm ci
```

复制配置模板：

```powershell
Copy-Item agent.config.example.json agent.config.json
```

编辑 `agent.config.json`：

```json
{
  "PLATFORM_WS_URL": "ws://127.0.0.1:8889/api/v1/app/agents/ws",
  "AGENT_TOKEN": "创建执行机时返回的明文 Token",
  "HOST_FINGERPRINT": "",
  "SCRCPY_CODEC_OPTIONS": "profile=1,max-bframes=0",
  "ADB_PATH": "adb"
}
```

说明：

| 字段 | 说明 |
| --- | --- |
| `PLATFORM_WS_URL` | Agent 连接的是 AppGateway，不是前端端口；本地默认 `ws://127.0.0.1:8889/api/v1/app/agents/ws` |
| `AGENT_TOKEN` | 执行机创建/轮转响应中的一次性明文 Token |
| `HOST_FINGERPRINT` | 可留空；用于标识宿主机 |
| `SCRCPY_CODEC_OPTIONS` | 投屏编码参数，网络较差时可调整 |
| `ADB_PATH` | `adb` 命令或绝对路径 |

启动：

```bash
npm start
```

保持该终端运行。Agent 启动后会连接网关、上报心跳，并把已连接设备同步到平台。

## 6. 确认设备在线

进入 **App 自动化 → 设备管理**：

1. 顶部统计显示全部、在线、离线设备数量。
2. 执行机状态应出现在线/心跳正常。
3. 设备卡片显示机型、系统、分辨率、连接方式和在线状态。
4. 点击设备可打开实时控制或投屏。

如果平台仍显示离线：

- 检查 Agent 终端是否报连接失败或 401。
- 检查 Token 是否与当前执行机匹配。
- 检查网关端口是否为 8889，Agent URL 是否指向 `/api/v1/app/agents/ws`。
- 检查 `adb devices`。
- 检查宿主机防火墙和反向代理是否允许 WebSocket。
- 设备域为平台级资源，确认当前账号有设备查看权限。

### 6.1 APK 拖拽安装

设备管理顶部提供 **APK 快捷安装** 区域：

1. 将 `.apk` 拖入虚线区域，或点击选择文件。
2. 选择一台在线 Android 设备。
3. 点击 **安装到设备**。

安装流程：

```text
浏览器上传 APK → 后端创建持久任务 → app_tasks Worker
→ Agent 通过临时 token 下载 APK → adb install -r -t
```

规则与状态：

- 单文件最大 500 MB。
- 仅 Android 设备支持 APK 安装。
- 同一设备同时只允许一个 APK 安装任务。
- 任务状态包括：排队中、安装中、安装成功、安装失败。
- 任务状态保存在后端，并通过 Pinia store 持续轮询；切换到其他页面再返回，安装状态不会丢失。
- 文件安装结束后后端会清理临时 APK，历史任务状态保留。
- Beat 每 10 分钟运行清理任务：排队超过 2 小时、执行超过 1 小时的任务会标记失败并删除文件；无对应任务的孤儿 APK 超过 24 小时会删除。
- 清理阈值可通过 APK_INSTALL_QUEUED_TIMEOUT_S、APK_INSTALL_RUNNING_TIMEOUT_S、APK_INSTALL_FILE_TTL_S 和 APK_INSTALL_CLEANUP_INTERVAL_S 调整。
- 出现“排队中”时，检查 `app_tasks` Worker 是否启动。
- 远程部署时，`APP_APK_PUBLIC_BASE` 必须配置为 Agent 可访问的后端地址。

### 6.2 设备控制触控

在设备列表中点击「控制」打开的投屏弹框中，可直接用手指或鼠标操作真机：

| 能力 | Android（scrcpy） | 鸿蒙 / iOS（M-JPEG） |
| --- | --- | --- |
| 单点点击 / 滑动 | 支持 | 支持 |
| 多点触控 | 支持，最多 5 点同时按压 | 仅单点 |
| 双指缩放 | 支持（如相册、地图） | 不支持 |
| Ctrl + 滚轮缩放 | 支持（桌面端模拟捏合） | 不支持 |

说明：

- 触控按设备分辨率坐标注入，画布缩放后坐标自动换算。
- 抬起手指、关闭弹框、连接断开或页面失焦时，平台会主动释放所有触点，避免设备端出现“幽灵手指”。
- 观战模式只读，不会向设备注入任何触控。
- 手动录制当前只记录第一个触点，多指操作可正常控制设备，但不会完整写入录制步骤。

## 7. 智能操作台

进入 **App 自动化 → 智能操作台**，选择一台在线设备并点击开始。

常用方式：

| 方式 | 操作 |
| --- | --- |
| 自然语言执行 | 输入“打开设置并进入关于手机”，AI 解析后在真机执行 |
| 手动录制 | 在投屏上直接操作，系统把点击/输入沉淀为语义步骤 |
| 探索生成 | 给出目标，让 AI 自主探索并生成用例草稿 |

使用建议：

- 先执行单步指令，确认视觉模型和坐标正确。
- 录制时动作要短、目标明确，避免一次描述多个页面。
- 弹窗、授权页和随机广告应写成条件式。
- 保存前检查生成的 YAML 是否符合真实业务流程。
- 设备被任务独占时，其他操作台会话可能只能观战或等待。

### 7.1 探索轮数上限

探索生成时每个操作段最多重规划 N 轮（默认 20），每轮约一次视觉模型调用：

| 档位 | 适用场景 |
| --- | --- |
| 12 标准 | 单应用、步骤较少的简单目标 |
| 20 增强 | 多步骤流程（默认） |
| 30 复杂 | 登录 + 授权 + 新手指引等长流程 |

- 面板上的 **轮数** 下拉可按任务调整，越高越能处理复杂目标，模型成本也越高。
- 服务端默认值可用环境变量 `APP_EXPLORE_CYCLE_LIMIT` 或 `MIDSCENE_REPLANNING_CYCLE_LIMIT` 覆盖（范围 4-30）。
- 出现「单段内重规划达到上限」时：把目标拆成更小的步骤，或调高轮数上限后重试；已成功的前序段会保留为草稿。

## 8. App 用例与 YAML

App 用例以 Midscene YAML 保存。一个典型结构：

```yaml
tasks:
  - name: 启动应用并进入设置
    flow:
      - launch: "com.example.app"
      - sleep: 1500
      - aiTap: "点击右上角的设置按钮"
      - aiAct: "如果出现隐私弹窗，点击同意；如果没有出现则跳过"
      - sleep: 800
```

当前允许的动作：

```text
launch, aiAct, aiWaitFor, aiAssert, aiTap, aiInput, aiScroll, sleep,
back, home, pullGesture, keyboardPress
```

原则：

- `launch` 必须是流程第一步，用于保证起点。
- 语义动作使用自然语言描述，不要写脆弱的坐标。
- 弹窗处理要容错，不能假设每次都会出现。
- 页面跳转后增加合理等待，但不要用超长 `sleep` 掩盖问题。
- 等待界面就绪用 `aiWaitFor: "条件"`（可配 `timeout: 毫秒`），例如加载中的游戏：
  ```yaml
  - aiWaitFor: "游戏主界面加载完成"
    timeout: 90000
  ```
- `aiAct` 每条只描述一个明确动作；不要写成“如果有权限弹窗就点允许，否则一直等待”这类多分支指令，
  视觉规划器可能产生无效重规划，报错如“未提供步骤2的具体内容，无法继续执行”。
- 需要 2-5 指同时触摸（游戏手势、多点解锁等）用 `multiTouchTap`，坐标是设备当前朝向的像素坐标：
  ```yaml
  - multiTouchTap:
      points:
        - [540, 1200]
        - [620, 1240]
        - [700, 1280]
        - [780, 1320]
        - [860, 1360]
      durationMs: 120
  ```
  它走 scrcpy 控制通道注入（无需 root），与普通步骤按 YAML 书写顺序执行。
- YAML 结构或动作不合规会导致执行失败。

### 8.1 可视化与源码双模式

- 可视化编辑器支持上方全部常用动作（含 `aiAct`、`aiWaitFor`、`multiTouchTap`），拖动可排序；
- 含编辑器不认识的构造（`aiAssert`、额外字段等）时会自动留在 **YAML 源码** 模式，工具栏以提示文字说明原因；
- 源码模式可自由选中、复制、编辑，工具栏提供 **复制** 一键复制整段 YAML；
- 只读账号（无 `app_test:edit` 权限）打开时工具栏显示 **只读** 标记。

## 9. 智能导入 App 用例（Excel / YAML）

进入 **测试用例**，点击 **智能导入**，上传 `.xlsx` 或 `.yaml/.yml` 文件。

### 9.1 可识别列

| 字段 | 可识别表头 |
| --- | --- |
| 用例编号 | 用例编号、编号、用例 ID、ID |
| 模块 | 模块、所属模块、模块名称 |
| 测试内容 | 测试内容、用例描述、用例标题、标题、用例名称、测试步骤 |

### 9.2 处理流程

```text
Excel 前 10 行定位表头
  → 读取用例编号/模块/测试内容
  → 分批调用文本模型生成 Midscene YAML
  → 校验 tasks/flow/动作白名单
  → launch 首步归一化
  → 结构不合规则降级为单 aiAct 用例
  → 保存为新 App 用例
```

限制与结果：

- 单次最多 60 条。
- 生成通常需要 1—3 分钟。
- 可填写目标应用包名，生成 `launch` 步骤时需要。
- 返回结果会显示新增、降级模板和失败数量。
- 降级用例只包含“启动 + 一段 aiAct”，可执行但精确度较低，必须人工检查。

### 9.3 直接导入 YAML 文件

选择 `.yaml / .yml` 文件时走直接导入（**不调用大模型**）：

- 文件内每个 `task` 生成一条用例，名称取 `task.name`（缺省用“文件名-序号”）；
- 动作按 YAML 原样保存，支持 `launch / aiAct / aiWaitFor / aiAssert / aiTap / aiInput /
  aiScroll / aiDoubleClick / aiLongPress / sleep / 系统键 / multiTouchTap` 等；
- 文件需 UTF-8 编码、不超过 2MB。

示例：

```yaml
tasks:
  - name: 打开设置并调节音量
    flow:
      - launch: "com.android.settings"
      - aiWaitFor: "设置主界面加载完成"
        timeout: 60000
      - aiTap: "声音与振动"
      - sleep: 800
```

结构或动作不合法时会返回具体位置（如“第 2 个 task 第 3 步动作不支持：xxx”），整批不导入。

### 9.4 导入后必须做什么

1. 抽查生成的 YAML，确认 `launch` 包名正确。
2. 检查弹窗步骤是否条件化。
3. 在真机单独回放每条用例。
4. 对降级模板补充具体步骤。
5. 确认平台（安卓/鸿蒙/iOS）与设备一致。

## 10. 用例管理

- **分类**：新建/编辑用例时可填分类（可新建或选择已有分类），列表支持按分类筛选，
  名称后展示分类标签；
- **人工归类**：勾选用例后点「设置分类」批量归类，或点行内「归类」单条修改；
  分类留空即清除；
- **批量删除**：勾选多条用例后点「批量删除」，二次确认后删除（需 app_test:delete 权限）；
- **导入**：Excel 智能导入与 YAML 直接导入生成的用例同样支持分类与批量删除。

## 11. 用例回放

在 **测试用例** 列表中点击 **回放**，选择在线设备。系统会创建执行任务并进入执行记录。

注意：

- 用例平台与设备平台不一致时，`launch` 和系统 shell 类步骤会失败。
- 纯语义步骤可能跨平台执行，但不代表业务一致。
- 回放前确保目标 App 已安装。
- 设备被其他任务占用时，需要等待或释放占用。

## 12. 测试套件

进入 **App 自动化 → 测试套件**：

1. 创建套件并选择默认执行设备。
2. 添加启用的 App 用例。
3. 调整用例顺序，启用或停用单条用例。
4. 点击执行，选择在线设备并提交。
5. 在套件详情和 **执行记录** 查看逐条结果。

### 11.1 连续流程语义

套件按顺序执行，但**只在第一条用例开始前回到桌面**。后续用例承接上一条结束时的界面状态。

这是为了让首次启动、引导页、登录后连续操作等流程不被“逐条回桌面”打断。

如果某条用例需要独立起点，请在该用例 YAML 的第一步明确写入：

```yaml
- launch: "com.example.app"
```

或写入 `home` 后再 `launch`。不要依赖套件自动为每条用例重置环境。

### 11.2 套件执行“排队中”

套件执行属于 `app_tasks` 队列。出现排队时依次检查：

1. 是否启动 `worker -Q app_tasks`。
2. Worker 是否在线且能消费其他 App 任务。
3. Redis 中 `app_tasks` 是否有积压。
4. Agent 和设备是否在线。
5. 任务是否被取消但状态尚未回收。

详见 [Worker 与任务监控](/workspace/manual/worker-monitoring)。

### 11.3 中断执行

执行中的套件或单用例可以在 **执行记录** 页点击行内 **中断** 按钮停止：

- 排队中的任务直接转「已取消」，不再占用队列；
- 执行中的任务由 Worker 每 2 秒轮询取消标志，确认后向 Agent 发送 abort，结束当前用例并释放设备；
- 已执行完成的步骤和报告会保留。

提交新执行时若提示「该套件在此设备上已有进行中的执行任务」，确认框会询问是否 **中断并重跑**：确认后自动中断旧任务，并在旧任务收尾后重新提交（约几秒）。

中断接口要求 `ai_task:manage` 权限；无该权限的账号只能等待任务自然结束。

## 13. App 自动化常见问题

| 现象 | 原因与处理 |
| --- | --- |
| 设备列表有设备但一直离线 | Agent 未连接、Token 错误、心跳超时或 ADB 掉线 |
| 投屏黑屏 | 网关未启动、编码参数不兼容、设备锁未获取 |
| 点击位置偏移 | 视觉模型家族错误、分辨率/缩放异常、模型能力不匹配 |
| YAML 执行失败 | 动作不在白名单、launch 位置错误、包名不存在 |
| 套件一直排队 | `app_tasks` 队列没有 Worker |
| 任务需要中途停止 | 执行记录行内「中断」，或任务中心取消任务 |
| `runAdbShell: pm clear` 报 CLEAR_APP_USER_DATA 权限错误 | 部分厂商（OPPO/ColorOS 等）限制 shell 清数据；改用「应用信息 → 存储 → 清除数据」界面步骤（`am start -a android.settings.APPLICATION_DETAILS_SETTINGS -d package:<包名>` + aiTap） |
| `runAdbShell` 报 `command returned stderr`（如 Warning: Activity not started…） | Midscene 只要 stderr 非空即判失败；在命令末尾追加 `2>/dev/null`，或先 force-stop 目标应用再启动 |
| 套件后续用例起点错误 | 套件只在首条按 Home；后续用例需自行 launch/home |
| 智能导入大量降级 | 文本模型输出不合规、模型能力不足或内容描述太模糊 |
| 设备被占用 | 其他会话或任务持有设备锁，等待释放或由有权限用户强制释放 |

## 14. 安全与稳定性

- Agent Token 是设备控制凭证，按密钥管理。
- 不要在共享设备上保存个人账号密码；使用测试账号和专用数据。
- 批量执行前先跑一条冒烟用例。
- 长流程增加检查点，不要用一个巨大的 aiAct 完成整条业务。
- 设备执行结束后确认锁已释放，避免影响下一轮任务。
