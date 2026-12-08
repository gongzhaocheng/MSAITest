<div align="center">
  <img src="assets/logo.svg" alt="蜂巢AITest平台 Logo" width="88" />

  <h1>蜂巢AITest平台</h1>

  <p><strong>AI 驱动的测试资产、自动化执行与质量监控平台</strong></p>
  <p>功能测试 · App 自动化 · 项目知识库 · AI Agent · 任务监控</p>

  <p>
    <a href="#快速开始"><strong>快速开始</strong></a> ·
    <a href="#核心能力">核心能力</a> ·
    <a href="#app-自动化与设备接入">App 接入</a> ·
    <a href="#使用文档模块">使用文档</a> ·
    <a href="#开源版与正式版">版本对比</a> ·
    <a href="https://www.mstest.vip/workspace/manual">在线产品手册</a>
  </p>
</div>

> 本仓库是 **蜂巢AITest平台开源版源码快照**。项目、知识库、功能测试、App 自动化、缺陷、报表、任务监控和常用工具等模块包含源码；接口自动化、Web 自动化、性能测试等完整能力见[开源版与正式版](#开源版与正式版)。

## 项目简介

蜂巢AITest平台把需求、用例、项目知识、App 自动化、执行任务和质量报表放在同一个项目工作区中，并接入用户自己的大模型服务，辅助完成需求理解、用例生成、Excel 解析和真机视觉操作。

推荐使用闭环：

```text
配置模型 → 创建项目 → 沉淀知识/需求 → 编写或导入用例
        → 人工评审 → 自动化执行 → 查看报表与缺陷 → 回归
```

AI 生成成功、用例评审通过和自动化实际执行通过是三个不同结果。模型输出必须结合项目上下文进行人工确认。

## 核心能力

| 模块 | 当前开源版能力 |
| --- | --- |
| 项目与权限 | 项目管理、成员、模块、环境、数据库连接、全局函数、角色与操作日志 |
| 项目概览与报表 | 测试资产、执行汇总、缺陷质量、AI 提效 |
| AI Agent 中心 | AI 智能助手、Agent 经验、AI 任务与执行任务监控 |
| 大模型配置 | 文本、视觉、嵌入、重排模型；连接验证与视觉模型家族选择 |
| 项目知识库 | 文档上传与解析、知识内容、语义检索、知识图谱 |
| 功能测试 | 需求管理、用例管理、人工评审、Excel 导入/导出 |
| App 自动化 | 设备与执行机、实时投屏、智能操作台、Midscene YAML 用例、套件连续回放、执行记录 |
| AI 造数中心 | 文件数据集、测试数据集 |
| 任务监控 | `ai_tasks` / `app_tasks` Worker、队列积压、Agent 任务、用例执行、定时任务 |
| 缺陷与工具 | 缺陷跟踪；JSON、Diff、编解码、时间戳、Hash |
| 使用文档 | 内置 10 个章节，支持全文搜索、目录定位、上下篇和返回原页面 |

### 当前源码快照重点

- **功能测试 Excel 导入**：自动识别表头，支持用例编号、标题、模块、优先级、前置条件、步骤和预期结果；导入后默认进入 **待评审**。
- **App 用例智能导入**：上传 Excel 后调用文本模型生成 Midscene YAML，校验动作白名单并归一化 `launch` 首步；不合规输出降级为单 `aiAct` 用例。
- **App 套件连续流程**：按顺序执行启用用例，仅在第一条用例前回到桌面，后续用例承接上一条的界面状态；需要独立起点时在 YAML 中自行 `launch`/`home`。
- **独立 App Gateway**：`backend/gateway_main.py` 提供投屏、设备控制和 Agent WebSocket 网关入口。
- **Worker 与队列监控**：可观察 Worker 在线状态、队列积压和“有任务无 Worker”的异常状态。
- **内置使用文档**：登录后访问 `/workspace/manual`，源文件位于 `frontend/src/docs/manual/chapters/`。

## 技术架构

```mermaid
flowchart LR
    Browser[浏览器 / Vue 3 工作台] --> API[FastAPI 业务服务 :8888]
    API --> MySQL[(MySQL)]
    API --> Redis[(Redis)]
    Redis --> AIWorker[Celery AI Worker]
    AIWorker --> LLM[文本 / 视觉 / 嵌入 / 重排模型]
    AIWorker --> MySQL
    Redis --> AppWorker[Celery App Worker]
    AppWorker --> Gateway[AppGateway :8889]
    Gateway <-->|WebSocket| Agent[宿主机 App Agent]
    Agent --> Android[Android / ADB]
    Agent --> Harmony[HarmonyOS / HDC]
    Agent --> IOS[iOS / WDA]
```

| 层次 | 技术 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite、Element Plus、Pinia、ECharts、CodeMirror |
| 后端 | FastAPI、Pydantic、SQLAlchemy、MySQL |
| AI 编排 | LangChain、LangGraph、用户级大模型配置与视觉模型家族选择 |
| 异步任务 | Celery、Redis、`ai_tasks` / `app_tasks`、Beat |
| 知识检索 | 文档解析、文本分块、向量检索、全文检索、重排 |
| App 自动化 | AppGateway、Node.js Agent、Midscene、ADB / HDC / WDA |
| 文档渲染 | Markdown-it、highlight.js、DOMPurify |

## 快速开始

### 1. 环境要求

| 环境 | 要求 |
| --- | --- |
| Python | 3.13，使用 `uv` 管理依赖 |
| Node.js | 22.12 或更高版本 |
| pnpm | 10.x |
| MySQL | 8.0 或更高版本，需先创建数据库和应用账号 |
| Redis | 7.x，用于 Celery broker/result 和任务队列 |
| App 自动化 | ADB；鸿蒙/iOS 还需 HDC 或 WDA 环境 |

### 2. 配置并启动后端

```bash
cd backend
uv sync --frozen
cp .env.example .env
```

编辑 `backend/.env`：

| 配置项 | 说明 |
| --- | --- |
| `db_host`、`db_port`、`db_user`、`db_password`、`database` | MySQL 连接参数 |
| `SECRET_KEY` | 登录令牌签名密钥，使用随机值 |
| `admin_username`、`admin_password`、`admin_email` | 首次初始化管理员，仅首次建号生效 |
| `REDIS_URL` | Redis 地址 |
| `CELERY_BROKER_URL`、`CELERY_RESULT_BACKEND` | Celery 消息和结果存储 |
| `BACKEND_CORS_ORIGINS` | 前端来源，本地可设为 `http://localhost:5173` |
| `GATEWAY_INTERNAL_KEY` | 业务后端与 AppGateway 的内部通信密钥 |

启动业务 API：

```bash
uv run uvicorn main:app --host 127.0.0.1 --port 8888
```

- 业务接口文档：`http://127.0.0.1:8888/docs`
- 首次启动会执行基础建表和种子数据初始化
- 基础建表不等同于完整数据库迁移，详见[当前快照说明](#当前快照说明)

### 3. 启动后台 Worker

在 `backend/` 下分别启动：

```bash
# AI 生成、知识库解析/入库等任务
uv run celery -A app.tasks.celery_app worker -Q ai_tasks --loglevel=info

# App 单用例与套件执行
uv run celery -A app.tasks.celery_app worker -Q app_tasks --loglevel=info

# 定时任务派发；同一 Redis/数据库环境只启动一个 Beat
uv run celery -A app.tasks.celery_app beat --loglevel=info
```

若 AI 任务或 App 套件一直显示“排队中”，优先检查对应队列是否有 Worker，见[任务监控](frontend/src/docs/manual/chapters/worker-monitoring.md)。

### 4. 启动 AppGateway

```bash
cd backend
uv run uvicorn gateway_main:app --host 127.0.0.1 --port 8889
```

App 投屏和设备控制依赖该网关。只启动业务 API `:8888` 不能完成设备连接。

### 5. 启动前端

```bash
cd frontend
pnpm install --frozen-lockfile
cp .env.example .env
pnpm dev --host 127.0.0.1 --port 5173
```

访问 `http://127.0.0.1:5173`，使用 `backend/.env` 中配置的初始管理员账号登录。

### 6. 配置模型并验证

进入 **大模型配置**：

| 模型类型 | 用途 |
| --- | --- |
| 文本模型 | 需求理解、用例生成、评审、AI 助手、App Excel 智能导入 |
| 视觉模型 | 图片/截图理解、App 真机视觉定位 |
| 嵌入模型 | 知识库向量化与语义检索 |
| 重排模型 | 知识检索结果二次排序，可选 |

新增配置后先点击 **验证连接**，成功后再保存。App 视觉模型还必须选择与实际模型匹配的 **模型家族**，例如 `qwen3-vl`、`doubao-vision`、`glm-v`；家族错误会导致点击坐标静默偏移。

## App 自动化与设备接入

### 1. 确认设备

```bash
adb devices -l
```

Android 设备需要开启开发者模式和 USB 调试；状态必须是 `device`，不能是 `unauthorized` 或 `offline`。

### 2. 创建执行机

执行机代表运行 Agent 的宿主机。可在 **App 自动化 → 设备管理** 创建；若当前页面未显示入口，打开 `http://127.0.0.1:8888/docs` 调用：

```http
POST /api/v1/app/agents
```

```json
{
  "name": "本地执行机",
  "host_label": "Windows-Dev"
}
```

响应中的 `data.token` 是 Agent Token，**明文只返回一次**。轮转 Token 使用：

```http
POST /api/v1/app/agents/{agent_id}/rotate-token
```

### 3. 配置 Agent

```bash
cd app-agent
npm ci
cp agent.config.example.json agent.config.json
```

```json
{
  "PLATFORM_WS_URL": "ws://127.0.0.1:8889/api/v1/app/agents/ws",
  "AGENT_TOKEN": "创建执行机时返回的 Token",
  "HOST_FINGERPRINT": "",
  "SCRCPY_CODEC_OPTIONS": "profile=1,max-bframes=0",
  "ADB_PATH": "adb"
}
```

```bash
npm start
```

Agent 会连接 AppGateway、上报心跳并同步设备。进入 **设备管理** 确认执行机和设备在线后，可使用：

| 页面 | 用途 |
| --- | --- |
| 设备管理 | 查看执行机、设备、在线状态和投屏 |
| 智能操作台 | 自然语言执行、手动录制、AI 探索并沉淀 YAML |
| 测试用例 | 手动编辑、智能导入、选择设备回放 |
| 测试套件 | 编排多条用例并批量执行 |
| 执行记录 | 查看逐条结果、耗时和报告 |

> 设备被任务或控制会话占用时，其他会话需要等待或申请强制释放。生产环境建议通过 HTTPS/WSS 反向代理暴露 Gateway，并限制 Agent Token 的使用范围。

## 使用文档模块

开源版内置可检索的使用文档：

- 路由：`/workspace/manual`
- 入口：工作台侧栏、项目侧栏、顶部帮助按钮
- 章节：快速开始、大模型配置、项目配置、功能测试与 Excel 导入、App 自动化与设备接入、项目知识库、报表与缺陷、Worker 与任务监控、常用工具、常见问题
- 页面能力：全文搜索、正文锚点、本页目录、上一篇/下一篇、复制链接、返回原页面
- 文档源文件：`frontend/src/docs/manual/chapters/`

## 功能测试 Excel 导入

入口：**功能测试 → 用例管理 → 导入 Excel**

可识别列：

| 平台字段 | 表头示例 |
| --- | --- |
| 用例编号 | 用例编号、编号、用例 ID、ID |
| 用例标题 | 用例标题、标题、用例名称、名称、测试内容、测试点、用例描述 |
| 所属模块 | 所属模块、模块、模块名称 |
| 优先级 | 优先级、优先级别 |
| 前置条件 | 前置条件、预置条件、前提条件 |
| 测试步骤 | 测试步骤、操作步骤、步骤 |
| 预期结果 | 预期结果、期望结果、预期 |

导入规则：

- 单次最多 500 行，标题超过 200 字会截断。
- 相同用例编号或标题的已有用例会自动跳过，文件内重复行也会跳过。
- 支持自动创建不存在的模块。
- 执行记录类列不导入。
- **导入后默认状态为“待评审”**，避免外部表格未经确认直接进入可信测试资产。

## App 用例智能导入

入口：**App 自动化 → 测试用例 → 智能导入**

处理流程：

```text
Excel 前 10 行识别表头
  → 读取用例编号 / 模块 / 测试内容
  → 分批调用文本模型生成 Midscene YAML
  → 校验 tasks/flow 结构与动作白名单
  → 归一化 launch 为流程首步
  → 不合规结果降级为单 aiAct 用例
```

限制与说明：

- 支持 `.xlsx`，单次最多 60 条。
- 可填写目标应用包名，用于生成 `launch` 步骤。
- 返回结果包含新增、降级和失败数量。
- 降级用例可执行但精确度较低，导入后必须在真机逐条回放并人工补充步骤。

## 目录结构

```text
.
├── assets/                         # Logo、微信二维码与界面截图
├── app-agent/                      # 宿主机设备代理（TypeScript / Node.js）
├── backend/
│   ├── app/
│   │   ├── api/                    # FastAPI 路由
│   │   ├── ai_core/                # AI Agent、LangGraph 任务与 Prompt
│   │   ├── gateway/                # AppGateway WebSocket/控制组件
│   │   ├── models/                 # SQLAlchemy 数据模型
│   │   ├── services/               # 业务服务
│   │   └── tasks/                  # Celery 任务与队列路由
│   ├── alembic/                    # 迁移脚本
│   ├── gateway_main.py             # AppGateway 启动入口
│   ├── main.py                     # 业务 API 启动入口
│   └── tests/                      # 后端测试
├── deploy/                         # Docker Compose 与 Nginx 配置
├── frontend/
│   ├── src/docs/manual/            # 内置使用文档与章节
│   ├── src/views/                  # 工作台与项目页面
│   └── package.json
└── README.md                       # 项目说明与启动手册
```

## 开源版与正式版

| 能力 | 开源版源码快照 | 正式版 |
| --- | --- | --- |
| 项目、成员、模块、环境与权限 | 包含 | 支持 |
| 文档、需求、功能用例与评审 | 包含 | 支持 |
| AI 用例生成、Excel 导入与知识库 | 包含，需配置模型 | 支持 |
| App 设备、操作台、用例、套件与执行 | 包含 | 支持完整流程 |
| AI 助手、任务监控、缺陷与报表 | 包含保留模块 | 覆盖完整产品模块 |
| 接口导入、接口用例与业务流 | 不包含 | 支持 |
| Web 自动化、页面与元素管理 | 不包含 | 支持 |
| 性能测试、多协议压测与报告 | 不包含 | 支持 |
| 获取方式 | 本仓库源码 | [www.mstest.vip](https://www.mstest.vip) |

正式版体验：[www.mstest.vip](https://www.mstest.vip)
咨询微信：`python771` / `TestDream888`

## 页面预览

![项目概览](assets/screenshots/commercial-overview.jpg)

![功能测试用例](assets/screenshots/functional-cases.jpg)

![App 智能操作台](assets/screenshots/app-console.jpg)

![Worker 节点监控](assets/screenshots/commercial-worker-monitor.jpg)

更多正式版界面截图见 `assets/screenshots/`。

## 开发验证

```bash
# backend/：不依赖真实 MySQL 的测试集合
uv run pytest -o addopts='' -p no:cacheprovider tests \
  --ignore=tests/knowledge/test_isolation_mysql.py

# frontend/：类型检查与生产构建
pnpm exec vue-tsc --noEmit
pnpm build

# app-agent/：设备代理单元测试
npm test
```

当前已验证：

- 前端 `vue-tsc --noEmit` 通过。
- 前端 `pnpm build` 通过；构建可能保留项目已有的重复对象键和大 chunk 提示。
- App Agent 测试本次在 Windows 运行 201 项，199 项通过；2 项 WDA 用例因 POSIX 路径期望失败，需在 macOS/WSL 或对应平台复核。

## 当前快照说明

当前开源精简版不包含开发资料、真实 `.env`、模型密钥、设备配置、数据库备份或在线演示站业务数据。

仍需注意：

- **数据库迁移**：`backend/alembic/` 已保留，但当前快照缺少 `backend/alembic.ini`；使用 Alembic 或容器部署前需要补齐迁移配置。
- **容器部署**：`deploy/` 中的数据库初始化依赖迁移配置，需先完成数据库迁移准备。
- **外部依赖**：真实模型服务、生产 MySQL/Redis 和真机设备的全链路需要在目标环境完成联调验证。
- **平台差异**：iOS 自动化依赖 WebDriverAgent、签名和 macOS 工具链；Android/鸿蒙分别依赖 ADB/HDC。
- **安全**：不要在 Issue、截图、日志或提交中暴露 API Key、Agent Token、数据库密码和真实用户数据。

## 配套课程

本仓库同时配套 **AI 测试落地应用实战（全栈测试开发）课程**，覆盖测试管理、数据库测试、接口自动化、Web 自动化、App 自动化和性能测试插件开发，以及大模型、RAG 与 Agent 应用质量评测。

- 课程大纲：[course-outline-v2.html](https://www.mstest.vip/course-outline-v2.html)
- 课程咨询微信：`python771` / `TestDream888`
- 扫码咨询：[微信二维码](assets/wechat-qr.jpg)

## 参与贡献

欢迎通过 Issue 反馈问题或建议，通过 Pull Request 参与改进。提交前请：

1. 说明问题背景、复现步骤、预期结果和实际结果。
2. 提供脱敏后的日志、截图或接口响应。
3. 不提交 `.env`、密钥、Token、数据库备份和设备私有配置。
4. 前端改动至少运行类型检查和构建；后端改动补充对应测试。

## 版权与授权

本仓库目前先公开源码，保留现有版权及用途说明，暂不新增统一的 `LICENSE` 文件。部分源文件保留课程配套代码的版权与用途限制；使用、修改与再分发前，请先确认适用授权并保留现有声明。

---

<p align="center">
  <strong>蜂巢AITest平台 · 让 AI 参与测试全流程</strong><br />
  <a href="https://www.mstest.vip">体验正式版</a> ·
  <a href="https://www.mstest.vip/workspace/manual">在线产品手册</a> ·
  <a href="https://www.mstest.vip/course-outline-v2.html">课程大纲</a>
</p>
