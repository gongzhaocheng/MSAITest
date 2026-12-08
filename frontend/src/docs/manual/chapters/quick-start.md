# 快速开始

蜂巢AITest平台是面向测试团队的 AI 质量工程平台。它把项目知识、需求、功能用例、App 自动化、执行监控和报表放在同一个项目工作区内，并通过大模型辅助理解需求、生成用例、解析 Excel 和驱动真机操作。

> 当前文档对应**开源版源码快照**。菜单和功能以本仓库实际提供的页面为准；正式版中的接口、Web、性能测试等模块不在本开源快照范围内。

## 1. 平台能做什么

| 模块 | 主要用途 |
| --- | --- |
| 项目概览与数据报表 | 查看测试资产、执行情况、缺陷质量和 AI 使用情况 |
| AI Agent 中心 | 使用 AI 助手、沉淀 Agent 经验 |
| 任务监控中心 | 查看 Worker、Agent 任务、用例执行和定时任务 |
| 项目配置 | 维护成员、模块、环境、数据库连接和全局函数 |
| 项目知识库 | 上传项目文档、检索知识、查看知识图谱 |
| AI 造数中心 | 管理文件数据集和测试数据集 |
| 功能测试 | 管理需求与功能用例，支持 Excel 导入和用例评审 |
| App 自动化 | 管理设备和执行机、自然语言录制、YAML 用例、套件回放 |
| 常用工具 | JSON、Diff、编解码、时间戳和 Hash 等测试辅助工具 |
| 缺陷管理 | 记录、跟踪和复盘缺陷 |

推荐工作流：

```text
配置模型 → 创建项目 → 维护知识/需求 → 编写或导入用例
        → 人工评审 → 执行自动化 → 查看报告与缺陷 → 回归
```

模型生成成功、用例评审通过、自动化实际执行通过是三个不同结果。任何 AI 生成内容都应经过人工确认。

## 2. 本地启动开源版

### 2.1 环境要求

- Python 3.13（建议）
- Node.js 22.12 或更高版本
- pnpm 10.x
- MySQL 8.0 或更高版本
- Redis 7.x
- 运行 App 自动化时还需要 ADB 和一台可被宿主机识别的设备

### 2.2 启动后端

```bash
cd backend
uv sync --frozen
cp .env.example .env
```

编辑 `backend/.env`，至少确认以下配置：

| 配置 | 说明 |
| --- | --- |
| `db_host`、`db_port`、`db_user`、`db_password`、`database` | MySQL 连接参数 |
| `SECRET_KEY` | 登录令牌签名密钥，使用随机值 |
| `admin_username`、`admin_password`、`admin_email` | 首次启动时创建管理员 |
| `REDIS_URL` | Redis 地址 |
| `CELERY_BROKER_URL`、`CELERY_RESULT_BACKEND` | Celery 消息和结果存储 |
| `BACKEND_CORS_ORIGINS` | 本地可设为 `http://localhost:5173` |

启动业务后端：

```bash
uv run uvicorn main:app --host 127.0.0.1 --port 8888
```

启动后可访问 `http://127.0.0.1:8888/docs` 查看接口文档。

### 2.3 启动后台任务

分别打开终端，在 `backend/` 目录运行：

```bash
# AI 生成、知识库处理等任务
uv run celery -A app.tasks.celery_app worker -Q ai_tasks --loglevel=info

# App 自动化任务
uv run celery -A app.tasks.celery_app worker -Q app_tasks --loglevel=info

# 定时任务派发，同一环境只能启动一个 Beat
uv run celery -A app.tasks.celery_app beat --loglevel=info
```

### 2.4 启动前端

```bash
cd frontend
pnpm install --frozen-lockfile
cp .env.example .env
pnpm dev --host 127.0.0.1 --port 5173
```

浏览器访问 `http://localhost:5173`，使用 `backend/.env` 中配置的初始管理员账号登录。

### 2.5 可选：启动 App Gateway

App 自动化的投屏与设备控制需要独立网关：

```bash
cd backend
uv run uvicorn gateway_main:app --host 127.0.0.1 --port 8889
```

随后按 [App 自动化](/workspace/manual/app-test) 配置宿主机 Agent 和设备。

## 3. 创建第一个项目

登录后进入 **我的项目**，点击 **创建新项目**，填写项目名称和说明。创建后进入项目工作区。

建议先完成三件事：

1. 在 **项目配置 → 成员管理** 中添加项目成员并分配角色。
2. 在 **项目配置 → 模块管理** 中建立业务模块，例如“登录”“首页”“支付”。
3. 在 **大模型配置** 中准备文本模型；需要 App 视觉定位时再准备视觉模型。

## 4. 跑通第一条用例

### 4.1 功能测试

1. 进入 **功能测试 → 需求管理**，创建需求或补充需求背景。
2. 进入 **功能测试 → 用例管理**，点击 **新建用例** 手工填写，或点击 **导入 Excel**。
3. 导入的用例默认进入 **待评审**。检查标题、模块、优先级、前置条件、步骤和预期结果后完成评审。
4. 在用例列表按状态、模块、优先级筛选并导出需要的用例。

### 4.2 App 自动化

1. 启动 AppGateway 和宿主机 App Agent。
2. 进入 **App 自动化 → 设备管理**，确认执行机和设备在线。
3. 进入 **智能操作台**，选择在线设备，用自然语言描述操作并录制步骤。
4. 保存为 App 用例后，在 **测试用例** 中选择设备回放。
5. 在 **测试套件** 中编排多条用例，批量执行并到 **执行记录** 查看结果。

## 5. 使用建议

- 先小范围验证模型、设备和权限，再批量导入或批量执行。
- Excel 导入不是“自动通过”：外部用例必须经过评审才能作为可靠测试依据。
- App 用例优先从真实操作录制沉淀，不要只依赖模型猜测控件。
- 出现任务长期排队时，先检查对应 Celery 队列是否有 Worker，再检查设备是否在线。
- 生产环境不要把 API Key、Agent Token、数据库密码写入文档、截图或提交记录。
