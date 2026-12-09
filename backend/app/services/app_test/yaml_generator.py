"""App 用例 Excel → Midscene YAML 智能生成（LLM）。

流程：openpyxl 解析表格（用例编号/模块/测试内容）→ 分批调用用户默认文本模型
→ 严格校验 YAML（tasks/flow/动作白名单）→ 失败行回退为单 aiAct 用例。
"""

from __future__ import annotations

import io
import json
import re
from typing import Any

import yaml

_HEADER_ALIASES = {
    "code": {"用例编号", "编号", "用例id", "id"},
    "module": {"模块", "所属模块", "模块名称"},
    "content": {"测试内容", "用例描述", "用例标题", "标题", "用例名称", "测试步骤"},
}

_ALLOWED_ACTIONS = {
    "launch", "aiAct", "aiWaitFor", "aiTap", "aiInput", "aiScroll", "sleep",
    "back", "home", "pullGesture", "keyboardPress",
}

# 用户上传 YAML 直接导入时允许的动作（比 AI 生成白名单更宽：含系统键、断言、
# 双击/长按与平台扩展的 multiTouchTap）
_DIRECT_IMPORT_ACTIONS = _ALLOWED_ACTIONS | {
    "aiAssert",
    "aiDoubleClick",
    "aiLongPress",
    "aiKeyboardPress",
    "Swipe",
    "PullGesture",
    "KeyboardPress",
    "AndroidHomeButton",
    "AndroidBackButton",
    "AndroidRecentAppsButton",
    "IOSHomeButton",
    "multiTouchTap",
    # Midscene 原生 YAML/节点动作
    "runAdbShell",
    "terminate",
    "recentApps",
    "javascript",
    "runGherkinScenario",
    "logScreenshot",
    "recordToReport",
    "ai",
    "aiAction",
}

# 允许带同级字段的动作（其余动作必须单键）
_STEP_EXTRA_KEYS = {
    "aiInput": {"value"},
    "aiWaitFor": {"timeout"},
}

MAX_ROWS = 60
BATCH_SIZE = 8
DEFAULT_TARGET = "com.ea.simcitymobile.huawei"


def _norm(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).lower()


def parse_excel_rows(raw: bytes) -> list[dict[str, str]]:
    """解析 Excel：前 10 行内定位表头，返回 [{code, module, content}]。"""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        for hi, row in enumerate(rows[:10]):
            mapping: dict[str, int] = {}
            for idx, cell in enumerate(row):
                h = _norm(cell)
                if not h:
                    continue
                for field, aliases in _HEADER_ALIASES.items():
                    if field not in mapping and h in aliases:
                        mapping[field] = idx
            if "content" not in mapping:
                continue

            def cell_text(r: tuple, field: str) -> str:
                idx = mapping.get(field)
                if idx is None or idx >= len(r):
                    return ""
                return str(r[idx] or "").strip()

            out: list[dict[str, str]] = []
            for r in rows[hi + 1:]:
                content = re.sub(r"\s+", " ", cell_text(r, "content")).strip()
                if not content:
                    continue
                out.append(
                    {
                        "code": cell_text(r, "code"),
                        "module": cell_text(r, "module"),
                        "content": content,
                    }
                )
                if len(out) >= MAX_ROWS:
                    break
            return out
    return []


_SYSTEM_PROMPT = """你是资深 App 自动化用例工程师。请把给定的测试描述转换为 Midscene Android YAML 用例。

只输出 JSON 数组，不要输出任何解释、不要使用 markdown 代码块。数组元素格式：
{"index": <与输入相同的序号>, "name": "<用例名称，不超过40字>", "yaml": "<完整 YAML 字符串>"}

YAML 规范：
- 顶层为 tasks 数组，每项含 name 与 flow；flow 为动作数组
- 允许的动作：launch / aiAct / aiWaitFor / aiTap / aiInput / aiScroll / sleep / back / home / pullGesture / keyboardPress
- aiWaitFor 为等待条件（主键 aiWaitFor，可加同级 timeout 毫秒），如 {"aiWaitFor": "游戏主界面加载完成", "timeout": 90000}；其余动作必须单键对象
- launch 的参数是应用包名（字符串）；aiTap / aiInput / aiAct 参数为中文自然语言描述
- 测试描述里出现的坐标、控件描述尽量转换为 aiTap/aiAct 的自然语言（如「点击右上角的设置按钮」）
- flow 第一步必须是 launch: "__TARGET__"，禁止在其前面写「回到桌面 / 找图标 / 点击图标」等步骤
- 弹窗类操作写成条件式 aiAct，例如：「如果出现 XX 弹窗，点击同意；如果没有出现则跳过」
- 加载/页面就绪的等待用 aiWaitFor（配合 timeout），不要写成 aiAct 里的「一直等待」分支
- YAML 字符串中的换行必须转义为 \\n

示例：
{"index": 0, "name": "启动模拟城市", "yaml": "tasks:\\n  - name: 启动模拟城市\\n    flow:\\n      - launch: \\"com.ea.simcitymobile.huawei\\"\\n      - sleep: 800"}
{"index": 1, "name": "同意授权登录", "yaml": "tasks:\\n  - name: 同意授权登录\\n    flow:\\n      - aiAct: \\"如果出现授权页，点击「我已阅读并同意以上内容」；如果没有出现则跳过\\"\\n      - sleep: 800"}
"""


def build_human_prompt(rows: list[dict[str, str]], offset: int) -> str:
    payload = [
        {
            "index": offset + i,
            "code": r["code"],
            "module": r["module"],
            "content": r["content"],
        }
        for i, r in enumerate(rows)
    ]
    return json.dumps(payload, ensure_ascii=False)


def extract_json_array(text: Any) -> list[dict]:
    raw = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    start = raw.find("[")
    end = raw.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        data = json.loads(raw[start : end + 1])
        return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
    except Exception:
        return []


def validate_yaml(text: str) -> bool:
    """tasks/flow 结构 + 动作白名单校验（防模型臆造动作）。"""
    try:
        data = yaml.safe_load(text)
    except Exception:
        return False
    if not isinstance(data, dict):
        return False
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return False
    for task in tasks:
        if not isinstance(task, dict):
            return False
        flow = task.get("flow")
        if not isinstance(flow, list) or not flow:
            return False
        for step in flow:
            if not isinstance(step, dict) or len(step) != 1:
                return False
            if next(iter(step)) not in _ALLOWED_ACTIONS:
                return False
    return True


class YamlImportError(ValueError):
    """直接导入 YAML 的结构/动作错误（接口原样回给前端）。"""


def parse_yaml_import(text: str, fallback_name: str = "导入用例") -> list[dict[str, str]]:
    """解析用户上传的 Midscene YAML：每个 task 生成一条用例。

    返回 [{"name": ..., "yaml": ...}]；结构或动作不合法抛 YamlImportError。
    多 task 文件按 task 拆分，保证一条用例对应一个可独立回放的 tasks 段。
    """
    try:
        data = yaml.safe_load(text)
    except Exception as exc:  # noqa: BLE001 —— 解析错误统一转成可读提示
        raise YamlImportError(f"YAML 解析失败：{exc}") from exc
    if not isinstance(data, dict):
        raise YamlImportError("YAML 顶层必须是对象（需包含 tasks 列表）")
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise YamlImportError("YAML 缺少非空的 tasks 列表")
    items: list[dict[str, str]] = []
    for ti, task in enumerate(tasks, start=1):
        if not isinstance(task, dict):
            raise YamlImportError(f"第 {ti} 个 task 不是对象")
        flow = task.get("flow")
        if not isinstance(flow, list) or not flow:
            raise YamlImportError(f"第 {ti} 个 task 缺少非空的 flow")
        for si, step in enumerate(flow, start=1):
            if not isinstance(step, dict) or not step:
                raise YamlImportError(f"第 {ti} 个 task 第 {si} 步不是对象")
            keys = list(step.keys())
            action = next((k for k in keys if k in _DIRECT_IMPORT_ACTIONS), None)
            if action is None:
                raise YamlImportError(f"第 {ti} 个 task 第 {si} 步动作不支持：{keys[0]}")
            extra = set(keys) - {action}
            allowed_extra = _STEP_EXTRA_KEYS.get(action, set())
            if extra - allowed_extra:
                bad = ", ".join(sorted(str(k) for k in extra - allowed_extra))
                raise YamlImportError(f"第 {ti} 个 task 第 {si} 步存在不支持的字段：{bad}")
        name = str(task.get("name") or "").strip() or f"{fallback_name}-{ti}"
        yaml_text = yaml.safe_dump(
            {"tasks": [task]}, allow_unicode=True, sort_keys=False
        )
        items.append({"name": name[:128], "yaml": yaml_text})
    return items


def normalize_flow(text: str, target_app: str) -> str:
    """归一化：launch 必须位于第一步；缺失时自动补 launch + settle。

    生成模型偶发把「回桌面找图标」写在 launch 前或干脆不写 launch，
    回放起点不确定；此处兜底保证每条用例都从启动应用开始。
    """
    try:
        data = yaml.safe_load(text)
    except Exception:
        return text
    if not isinstance(data, dict):
        return text
    changed = False
    for task in data.get("tasks") or []:
        if not isinstance(task, dict):
            continue
        flow = task.get("flow")
        if not isinstance(flow, list) or not flow:
            continue
        idx = next(
            (i for i, step in enumerate(flow) if isinstance(step, dict) and "launch" in step),
            None,
        )
        if idx is None and target_app:
            flow.insert(0, {"launch": target_app})
            flow.insert(1, {"sleep": 1500})
            changed = True
        elif idx is not None and idx > 0:
            flow.insert(0, flow.pop(idx))
            changed = True
    if not changed:
        return text
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def fallback_yaml(name: str, content: str, target_app: str = "") -> str:
    flow: list[dict] = []
    if target_app:
        flow.extend([{"launch": target_app}, {"sleep": 1500}])
    flow.extend([{"aiAct": content}, {"sleep": 800}])
    return yaml.safe_dump(
        {"tasks": [{"name": name, "flow": flow}]},
        allow_unicode=True,
        sort_keys=False,
    )


def normalize_name(code: str, module: str, content: str, model_name: Any) -> str:
    name = str(model_name or "").strip()
    if not name:
        short = content[:30] + ("…" if len(content) > 30 else "")
        name = (f"{code} {short}" if code else short).strip()
    name = re.sub(r"\s+", " ", name)[:128].strip()
    return name or "未命名用例"


async def generate_items(
    llm: Any, rows: list[dict[str, str]], target_app: str
) -> list[dict[str, Any]]:
    """分批调用 LLM 生成 YAML；失败/不合规的行回退为单 aiAct 用例。"""
    from langchain_core.messages import HumanMessage, SystemMessage

    system = _SYSTEM_PROMPT.replace("__TARGET__", target_app or DEFAULT_TARGET)
    items: list[dict[str, Any]] = []
    for offset in range(0, len(rows), BATCH_SIZE):
        chunk = rows[offset : offset + BATCH_SIZE]
        parsed: dict[int, dict] = {}
        try:
            msg = await llm.ainvoke(
                [SystemMessage(content=system), HumanMessage(content=build_human_prompt(chunk, offset))]
            )
            for entry in extract_json_array(getattr(msg, "content", "")):
                try:
                    parsed[int(entry.get("index", -1))] = entry
                except (TypeError, ValueError):
                    continue
        except Exception:
            parsed = {}

        for i, row in enumerate(chunk):
            idx = offset + i
            got = parsed.get(idx) or {}
            name = normalize_name(row["code"], row["module"], row["content"], got.get("name"))
            ytext = str(got.get("yaml") or "").strip()
            degraded = False
            if not validate_yaml(ytext):
                ytext = fallback_yaml(name, row["content"], target_app)
                degraded = True
            else:
                ytext = normalize_flow(ytext, target_app)
            items.append(
                {
                    "code": row["code"],
                    "name": name,
                    "yaml": ytext,
                    "degraded": degraded,
                }
            )
    return items
