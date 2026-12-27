"""演示视频脚本回归：镜头时长合计、引用素材真实存在、诚实状态标注齐全。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "docs/demo/视频脚本.md"


def main():
    text = SCRIPT.read_text(encoding="utf-8")

    shots = re.findall(r"^### 镜头 (\d+)（(\d+)s）", text, re.M)
    assert len(shots) >= 6, shots
    assert [int(n) for n, _ in shots] == list(range(1, len(shots) + 1)), shots
    total = sum(int(s) for _, s in shots)
    assert 120 <= total <= 200, total

    # 脚本引用的仓库路径必须真实存在，拍摄时不扑空
    refs = set(re.findall(r"`((?:docs|tools|tests|eval|src)/[^`\s]+)`", text))
    assert refs, "脚本未引用任何素材"
    for ref in refs:
        assert (ROOT / ref).exists(), f"引用不存在: {ref}"

    # 诚实口径：未录制未发布、真机未验证、发布须本人点头
    for marker in ["计划中，未录制、未发布", "hardware untested",
                   "须 Aldrich 亲手", "须 Aldrich 本人点头"]:
        assert marker in text, marker

    # 实测数字须有记录文件背书，不写无来源结论
    assert "14/14" in text
    assert (ROOT / "eval/host_matrix/records/2026-12-17-deepseek-opencode.json").exists()

    print(f"test_demo_script 通过（{len(shots)} 镜头，合计 {total}s，引用 {len(refs)} 处）")


if __name__ == "__main__":
    main()
