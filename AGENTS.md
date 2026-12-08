# AGENTS.md

> 本文件是蜂巢AITest平台的通用 AI 协作说明，适用于 Codex、Claude Code、Cursor、Windsurf、GitHub Copilot、Gemini CLI 等 AI 编程工具。支持 `AGENTS.md` 的工具会自动读取；其他工具请将本文件作为项目上下文手动加载。  
> 本文件是唯一规范源，不要在仓库中维护互相冲突的多份 AI 指令。

## 1. 项目定位

蜂巢AITest平台是一个 AI 驱动的测试资产与自动化执行平台，当前仓库为开源版源码快照。

核心模块：

- 项目、成员、模块、环境、数据库连接与权限
- 项目知识库、文档解析、知识检索与知识图谱
- 功能测试需求、用例、评审与 Excel 导入/导出
- App 自动化设备管理、实时投屏、智能操作台、用例、套件与执行记录
- AI Agent、AI 任务、Worker 与定时任务监控
- 文件数据集、测试数据集、缺陷与数据报表
- 常用测试工具
- 内置可检索使用文档

推荐业务流程：

```text
配置模型 → 创建项目 → 沉淀知识/需求 → 编写或导入用例
        → 人工评审 → 自动化执行 → 查看报表与缺陷 → 回归
```

## 2. 开始工作前

1. 先阅读根目录 `README.md`。
2. 涉及具体功能时阅读 `frontend/src/docs/manual/chapters/` 中对应章节。
3. 检查 `git status`，不要覆盖用户未提交的改动。
4. 优先小范围修改，不做与当前任务无关的大规模重构。
5. 未经明确要求，不执行 `git commit`、`git push`、删除数据或重置分支。

## 3. 技术栈

| 层次 | 技术 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite、Element Plus、Pinia、Vue Router、ECharts |
| 后端 | FastAPI、Pydantic、SQLAlchemy Async、MySQL |
| AI 编排 | LangChain、LangGraph、用户级大模型配置 |
| 异步任务 | Celery、Redis、`ai_tasks` / `app_tasks`、Beat |
| 知识检索 | 文档解析、分块、向量检索、全文检索、重排 |
| App 自动化 | AppGateway、Node.js/TypeScript Agent、Midscene、ADB/HDC/WDA |
| 文档 | Markdown-it、highlight.js、DOMPurify |
| 测试 | Pytest、Node.js Test Runner、Vue TSC |

## 4. 本地启动

以下命令默认从仓库根目录开始，并分别使用独立终端。

### 4.1 后端 API

```bash
cd backend
uv sync --frozen
cp .env.example .env
uv run uvicorn main:app --host 127.0.0.1 --port 8888
```

- API 文档：`http://127.0.0.1:8888/docs`
- 首次启动会执行基础建表和种子数据初始化
- 不要修改或提交本地 `.env`

### 4.2 Celery Worker 与 Beat

```bash
cd backend

# AI、知识库、需求/用例生成
uv run celery -A app.tasks.celery_app worker -Q ai_tasks --loglevel=info

# App 单用例和套件执行
uv run celery -A app.tasks.celery_app worker -Q app_tasks --loglevel=info

# 定时任务派发；同一环境只启动一个 Beat
uv run celery -A app.tasks.celery_app beat --loglevel=info
```

### 4.3 AppGateway

```bash
cd backend
uv run uvicorn gateway_main:app --host 127.0.0.1 --port 8889
```

App 投屏、设备控制和 Agent WebSocket 依赖 `:8889`。只启动业务 API 不能连接设备。

### 4.4 前端

```bash
cd frontend
pnpm install --frozen-lockfile
cp .env.example .env
pnpm dev --host 127.0.0.1 --port 5173
```

访问 `http://127.0.0.1:5173`。

### 4.5 App Agent

```bash
cd app-agent
npm ci
cp agent.config.example.json agent.config.json
npm start
```

本地 `agent.config.json` 的关键配置：

```json
{
  "PLATFORM_WS_URL": "ws://127.0.0.1:8889/api/v1/app/agents/ws",
  "AGENT_TOKEN": "创建执行机时返回的一次性 Token",
  "ADB_PATH": "adb"
}
```

不要提交 `agent.config.json`。

## 5. 架构与数据流

```text
浏览器 / Vue 3
  ├─ HTTP /api/v1 → FastAPI :8888 → MySQL
  └─ WebSocket     → AppGateway :8889 → Agent → Android/HarmonyOS/iOS

Celery
  ├─ ai_tasks  → AI 生成、知识库解析/入库
  └─ app_tasks → App 用例/套件执行 → AppGateway → Agent
```

关键点：

- 前端开发代理将 `/api` 转发到 `127.0.0.1:8888`。
- 设备控制 WebSocket 需要转发到 `127.0.0.1:8889`。
- 任务长期“排队中”时，先检查对应 Celery 队列是否有 Worker。
- 设备是平台级资源；用例、套件和执行记录归属项目。

## 6. 目录地图

```text
frontend/
  src/api/                 API 客户端
  src/components/          通用组件与业务组件
  src/docs/manual/         内置使用文档与章节索引
  src/layouts/             工作台布局
  src/router/index.ts      路由
  src/stores/              Pinia 状态
  src/views/workspace/     工作台页面
  src/views/project-workspace/ 项目工作区页面

backend/
  app/api/                 FastAPI 路由
  app/models/              SQLAlchemy 模型
  app/schemas/             Pydantic Schema
  app/services/            业务服务
  app/crud/                数据访问
  app/ai_core/             AI Agent、LangGraph、Prompt
  app/gateway/             AppGateway WebSocket 与控制
  app/tasks/               Celery 任务和队列
  app/core/                配置、依赖、响应、存储
  tests/                   后端测试
  main.py                  业务 API 入口
  gateway_main.py          AppGateway 入口

app-agent/
  src/                     设备代理、ADB/HDC/WDA、投屏、自动化
  test/                    Agent 单元测试

deploy/                    Docker Compose 与 Nginx
assets/                    Logo 与界面资源
```

## 7. 必须保持的业务约束

### 7.1 功能用例 Excel 导入

- 单次最多 500 行。
- 表头在前 10 行内识别。
- 支持列：用例编号、用例标题/测试内容、模块、优先级、前置条件、测试步骤、预期结果。
- 相同编号或标题去重；文件内重复行跳过。
- 执行记录列不导入。
- **导入用例默认状态必须是 `pending_review`（待评审）**，不得默认设为已评审。
- 标题超过 200 字截断。
- 支持自动创建不存在模块。

### 7.2 App 用例智能导入

- 入口：App 自动化 → 测试用例 → 智能导入。
- 仅支持 `.xlsx`，单次最多 60 条。
- 读取用例编号、模块、测试内容。
- 使用文本模型生成 Midscene YAML。
- YAML 必须满足 `tasks` / `flow` 结构和动作白名单。
- 允许动作：`launch`、`aiAct`、`aiTap`、`aiInput`、`aiScroll`、`sleep`、`back`、`home`、`pullGesture`、`keyboardPress`。
- `launch` 必须是流程首步；缺失时按目标包名补齐。
- 不合规输出降级为单 `aiAct` 用例，并标记降级。
- 弹窗类操作应写成条件式。

### 7.3 App 套件执行

- 用例按 `sort_order` 顺序执行。
- 每条用例使用独立 Agent 会话和独立执行记录。
- **仅第一条用例开始前按 Home 键**。
- 后续用例承接上一条结束时的界面状态，避免首次启动、引导页和登录流程被逐条重置打断。
- 需要独立起点的用例，必须在其 YAML 首步自行 `launch` 或 `home`。
- App 执行任务必须进入 `app_tasks` 队列。

### 7.3.1 APK 安装任务

- 设备管理提供 APK 拖拽安装，仅支持在线 Android 设备。
- 上传 API 创建持久任务并投递 `app_tasks` 队列；Agent 通过临时下载 token 拉取 APK 后执行 `adb install -r -t`。
- 任务状态落库（queued/running/success/failed），前端 Pinia store 持续轮询；页面切换或重新进入设备管理必须能恢复状态。
- 同一设备同时只允许一个 APK 安装任务。
- `APP_APK_PUBLIC_BASE` 必须是 Agent 可访问的后端地址；临时 APK 安装结束后清理。

- Beat 定时任务 `app.tasks.app_device.cleanup_apk_installs` 每 10 分钟清理排队超时（默认 2h）、执行超时（默认 1h）、终止任务残留文件和超过 24h 的孤儿 APK。

### 7.4 设备与 Agent

- Agent Token 明文只在创建或轮转时返回一次，库存只保留哈希。
- 同一设备通常只允许一个控制会话；冲突时返回占用信息。
- 设备在线状态由心跳现算，不持久化为派生列。
- 投屏与设备控制必须经过 AppGateway。
- 生产环境应使用 HTTPS/WSS，并限制 Token 使用范围。

### 7.5 大模型配置

- 模型类型：`text`、`vision`、`embed`、`rerank`。
- 文本模型：需求理解、用例生成、评审、AI 助手、App Excel 智能导入。
- 视觉模型：图片理解与 App 视觉定位。
- 视觉模型必须选择正确的 `model_family`；家族错误会导致点击坐标静默偏移。
- 当前支持家族包括：`doubao-seed`、`doubao-vision`、`qwen3-vl`、`qwen2.5-vl`、`glm-v`、`auto-glm`、`gemini`、`vlm-ui-tars`、`vlm-ui-tars-doubao`、`gpt-5`、`kimi`、`xiaomi-mimo`。
- 新增或修改密钥后，必须先验证连接再保存。

### 7.6 权限

- 平台级权限与项目级权限分别校验。
- 设备/执行机属于平台资源，使用 `app_device:*` 权限。
- 项目资产需要项目成员身份和对应模块权限。
- 不要只依赖前端隐藏按钮；后端必须继续校验权限。

## 8. 开发规范

### 8.1 Python / 后端

- 使用 Python 3.13 类型注解。
- 数据访问使用异步 SQLAlchemy。
- 路由负责参数校验和权限依赖，业务逻辑放到 `app/services/`。
- 响应遵循现有 `ResponseModel` / `page_response` 结构。
- AI 任务遵循 `TaskSpec`、LangGraph 图和 `ai_core` 注册方式。
- 不在路由中硬编码模型、数据库或设备凭据。
- 新增任务时明确队列：AI 走 `ai_tasks`，App 执行走 `app_tasks`。

### 8.2 Vue / 前端

- 使用 Vue 3 Composition API 和 `<script setup lang="ts">`。
- 严格遵循 TypeScript 类型，不使用不必要的 `any`。
- UI 使用 Element Plus、现有通用组件和 CSS 变量。
- 不自造与设计系统冲突的颜色、圆角、阴影和间距。
- API 封装放在 `src/api/`，不要在页面里散落裸请求。
- 状态使用 Pinia，权限判断复用 `useUserStore`。
- 新路由加入 `src/router/index.ts`；侧栏入口同步更新。
- 页面文案默认中文。

### 8.3 品牌

- 对外名称统一为 **蜂巢AITest平台**。
- 前端标题、后端 `PROJECT_NAME`、README 和文档中的品牌保持一致。
- 默认 Logo：`frontend/src/assets/brand/logo.svg`。
- 不要重新引入旧品牌、商业版宣传、课程推广、联系方式或外部营销链接到 README。

### 8.4 文档

- README 只描述当前项目本身。
- 功能变更时同步更新：
  - `README.md`（如涉及启动、架构或主要能力）
  - `frontend/src/docs/manual/chapters/` 对应章节
  - `frontend/src/docs/manual/index.ts`（新增章节时）
- 文档默认中文，步骤应可执行，命令应明确工作目录。
- 不写入真实 API Key、Agent Token、数据库密码、手机号或用户数据。

### 8.5 文件与编码

- 源文件使用 UTF-8。
- 不要提交 `.env`、`agent.config.json`、日志、数据库备份、设备私有数据或构建产物。
- 不在代码中写死个人绝对路径。
- 删除文件、迁移数据库或修改部署配置前先确认影响范围。

## 9. 测试与完成标准

### 9.1 后端

```bash
cd backend
uv run pytest -o addopts='' -p no:cacheprovider tests \
  --ignore=tests/knowledge/test_isolation_mysql.py
```

修改具体模块时，优先先运行相关测试文件，再运行完整集合。

### 9.2 前端

```bash
cd frontend
pnpm exec vue-tsc --noEmit
pnpm build
```

- 类型检查必须通过。
- 构建允许保留项目已有的重复对象键和大 chunk 警告，但不能引入新的构建错误。
- UI 改动应在浏览器实际验证关键路径。

### 9.3 App Agent

```bash
cd app-agent
npm test
```

Windows 下部分 WDA 测试使用 POSIX 路径预期，可能失败；iOS/WDA 相关改动应在 macOS/WSL 或对应平台复核。

### 9.4 提交前检查

```bash
git diff --check
git status --short
```

确认：

- 没有密钥、Token、本地配置或日志。
- 没有无关文件。
- 文档、路由、侧栏和测试同步更新。
- 变更范围与用户请求一致。

## 10. 当前已知限制

- `backend/alembic/` 存在，但当前快照缺少 `backend/alembic.ini`。
- `deploy/` 容器部署依赖数据库迁移配置。
- 真实模型服务、生产 MySQL/Redis 和真机设备需要在目标环境联调。
- iOS 自动化依赖 WebDriverAgent、签名和 macOS 工具链。
- Windows 下 App Agent 的部分 WDA 测试存在路径平台差异。
- 前端构建存在项目已有的重复对象键和大 chunk 提示。
- 当前仓库不包含真实 `.env`、模型密钥、设备配置或业务备份。

## 11. AI 协作规则

1. 先理解现状，再修改；不要凭空假设页面、接口或字段存在。
2. 搜索优先使用 `rg`，读取优先使用当前源码和测试。
3. 改动尽量小，保持现有架构、命名和 UI 风格。
4. 不擅自升级依赖、重构目录、修改数据库结构或删除迁移。
5. 不把错误日志中的敏感字段原样回显。
6. 新增功能时同时考虑权限、审计、失败回滚和 Worker 队列。
7. AI 生成内容必须可人工审核；不能把模型输出直接视为已验证结果。
8. 未明确要求时，不创建额外 AI 指令文件，不提交、不推送。
9. 用户要求“启动项目”时，按后端、Worker、Gateway、前端、Agent 的依赖顺序启动，并验证端口和健康状态。
10. 用户要求“连接设备”时，必须同时检查 ADB、Agent Token、AppGateway、Agent 心跳和设备在线状态。

---

维护本文件时保持简洁、可执行、与当前源码一致。若实现与文档冲突，以源码和测试为准，并同步修正文档。
