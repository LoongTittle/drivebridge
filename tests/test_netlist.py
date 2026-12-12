"""Protel2 合成网表与 CLI 协议测试，不依赖已安装的编辑器。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.netlist import compare_netlist, read_protel
from drivebridge.parser import parse_project
from drivebridge.pipeline import build

FIXTURES = Path(__file__).parent / "fixtures"
DEMO = FIXTURES / "RealDemo"
NETS = FIXTURES / "netlists"


def main():
    text = (NETS / "expected.net").read_text(encoding="utf-8")
    board = parse_project(DEMO)
    decorated = "\ufeff[\nU1\nLQFP48\n]\n" + text.replace("U1-25", "U1-25 Part-25 Input")
    result = compare_netlist(board, decorated.replace("\n", "\r\n"))
    assert result["matched"] == 4 and result["status"] == "match"
    for malformed in ("", "()", "(\nN\nU1-1", "(\nN\n)\n", text + text,
                      text.replace("U1-25", "U2-5"), text.replace("U1-25", "?")):
        try:
            read_protel(malformed)
        except ValueError:
            continue
        raise AssertionError(malformed)
    missing = compare_netlist(board, text.replace("U1-25", "U3-4"))
    assert {row["endpoint"] for row in missing["differences"]} == {"U3-4", "U1-25"}
    board["components"][0]["pins"][0]["number"] = ""
    assert compare_netlist(board, text)["unresolved"][0]["pin"] == "PB6"

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bad = root / "swapped"
        assert build(DEMO, bad, netlist=NETS / "swapped.net")["status"] == "blocked"
        assert not (bad / "generated").exists()
        diff = json.loads((bad / "netlist_diff.json").read_text(encoding="utf-8"))
        assert [d["endpoint"] for d in diff["differences"]] == ["U2-5", "U2-6"]
        assert diff["matched"] == 2
        real_run = subprocess.run

        def simulated(cmd, **kwargs):
            if cmd[0] != "lceda-pro":
                return real_run(cmd, **kwargs)
            assert cmd[1:5] == ["invoke", "--session", "demo", "--code"]
            assert cmd[5].index("waitForAllDocsConsistent") < cmd[5].index("getNetlistFile")
            assert "Protel2" in cmd[5] and "save(" not in cmd[5]
            return subprocess.CompletedProcess(cmd, 0, json.dumps(reply))

        with patch("subprocess.run", side_effect=simulated):
            reply = {"ok": True, "value": {"netlist": text}}
            ok = build(DEMO, root / "ok", session="demo")
            assert ok["netlist"]["matched"] == 4 and ok["host_link"]["status"] == "pass"
            for i, reply in enumerate([{"ok": False}, {"ok": True, "value": None},
                                       {"ok": True, "value": {"netlist": ""}}]):
                out = root / str(i)
                result = build(DEMO, out, session="demo")
                assert result["status"] == "error" and result["stage"] == "netlist"
                assert not (out / "generated").exists()
    print("test_netlist: ALL PASS")


if __name__ == "__main__":
    main()
