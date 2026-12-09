"""parse_yaml_import 单测：YAML 文件直接导入的拆分与校验。"""

import pytest

from app.services.app_test.yaml_generator import YamlImportError, parse_yaml_import


def test_single_task_with_multi_key_steps() -> None:
    text = """
tasks:
  - name: 打开设置
    flow:
      - launch: "com.android.settings"
      - aiWaitFor: "设置主界面加载完成"
        timeout: 90000
      - aiInput: "搜索框"
        value: "声音"
      - sleep: 800
"""
    items = parse_yaml_import(text, fallback_name="demo")
    assert len(items) == 1
    assert items[0]["name"] == "打开设置"
    assert "aiWaitFor" in items[0]["yaml"]
    assert "timeout: 90000" in items[0]["yaml"]
    assert "value: 声音" in items[0]["yaml"]


def test_multi_task_split_into_cases() -> None:
    text = """
tasks:
  - name: 任务一
    flow:
      - sleep: 100
  - flow:
      - sleep: 200
"""
    items = parse_yaml_import(text, fallback_name="导入")
    assert [i["name"] for i in items] == ["任务一", "导入-2"]
    assert len(items) == 2


def test_multi_touch_and_system_keys_allowed() -> None:
    text = """
tasks:
  - name: 五指
    flow:
      - multiTouchTap:
          points: [[1, 2], [3, 4]]
          durationMs: 120
      - AndroidHomeButton: {}
      - aiAssert: "页面显示桌面"
"""
    items = parse_yaml_import(text)
    assert len(items) == 1


def test_midscene_native_actions_allowed() -> None:
    text = """
tasks:
  - name: 原生动作
    flow:
      - runAdbShell: "pm list packages com.android.settings"
      - terminate: "com.android.settings"
      - recentApps: {}
      - javascript: "return 1"
      - recordToReport:
          title: "步骤记录"
      - aiWaitFor: "界面就绪"
        timeout: 1000
"""
    items = parse_yaml_import(text)
    assert len(items) == 1


@pytest.mark.parametrize(
    ("text", "match"),
    [
        ("foo: bar", "tasks"),
        ("tasks:\n  - name: x\n", "flow"),
        ("tasks:\n  - name: x\n    flow:\n      - unknownAction: abc\n", "动作不支持"),
        (
            "tasks:\n  - name: x\n    flow:\n      - aiTap: abc\n        extra: 1\n",
            "不支持的字段",
        ),
        ("tasks: []", "tasks"),
    ],
)
def test_invalid_yaml_rejected(text: str, match: str) -> None:
    with pytest.raises(YamlImportError, match=match):
        parse_yaml_import(text)