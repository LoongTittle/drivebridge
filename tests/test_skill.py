"""校验 Agent Skill 包与 MCP 工具面、证据边界口径保持一致（M6）。"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill/drivebridge/SKILL.md"


def mcp_tool_names() -> set[str]:
    tree = ast.parse((ROOT / "tools/agent.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and any(
            isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
            and d.func.attr == "tool" for d in node.decorator_list
        ):
            names.add(node.name)
    return names


def main():
    text = SKILL.read_text(encoding="utf-8")
    assert text.startswith("---\n"), "缺少 frontmatter"
    front = text.split("---", 2)[1]
    assert "name: drivebridge" in front
    assert "description:" in front and ".eprj3" in front

    tools = mcp_tool_names()
    assert tools, "未解析到 MCP 工具"
    for name in tools:
        assert f"`{name}`" in text, f"Skill 未覆盖工具 {name}"

    # 证据边界与状态口径不得在改版时丢失
    for phrase in ("不烧录", "blocked", "pass_with_warnings", "未验证项",
                   "计划中 / 已跑通 / 已验证", "不得宣称已核对"):
        assert phrase in text, f"Skill 缺少边界口径：{phrase}"

    # docs/agent.md 须能找到 Skill 包入口
    assert "skill/drivebridge/SKILL.md" in (
        ROOT / "docs/agent.md").read_text(encoding="utf-8")
    print("test_skill: ALL PASS")


if __name__ == "__main__":
    main()
