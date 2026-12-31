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
    decorated = "\ufeff[\nU1\nLQFP48\n]\n" + text.replace("U1-42", "U1-42 Part-42 Input")
    header = "PROTEL NETLIST 2.0\r\n"
    assert read_protel("\ufeff" + header + text) == read_protel(text)
    # 库中保留旧分部名称，实例用默认分部 ID 和明确的符号 UUID。
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "test.eprj3").touch()
        page = root / "main.esch2"
        src = next(DEMO.rglob("*.esch2")).read_text(encoding="utf-8")
        src = src.replace('"partId":"BME280.1","x":200', '"partId":"pid8a0e77bacb214e","x":200')
        src += '\n{"type":"ATTR","id":"sym"}||{"parentId":"c100000000000002","key":"Symbol","value":"sym-sensor-0001"}|\n'
        page.write_text(src, encoding="utf-8")
        assert compare_netlist(parse_project(root), header + text)["status"] == "match"
        extra = '{"type":"PIN","id":"other"}||{"partId":"another","x":0,"y":0}|\n'
        pos = src.index('\n', src.index('"uuid":"sym-sensor-0001"')) + 1
        page.write_text(src[:pos] + extra + src[pos:], encoding="utf-8")
        assert compare_netlist(parse_project(root), text)["status"] != "match"
    result = compare_netlist(board, decorated.replace("\n", "\r\n"))
    assert result["matched"] == 4 and result["status"] == "match"
    for malformed in (header + header + text, "PROTEL NETLIST 9.0\n" + text, "", "()", "(\nN\nU1-1", "(\nN\n)\n", text + text,
                      text.replace("U1-42", "U2-4"), text.replace("U1-42", "?")):
        try:
            read_protel(malformed)
        except ValueError:
            continue
        raise AssertionError(malformed)
    missing = compare_netlist(board, text.replace("U1-42", "U3-4"))
    assert {row["endpoint"] for row in missing["differences"]} == {"U3-4", "U1-42"}
    board["components"][0]["pins"][0]["number"] = ""
    assert compare_netlist(board, text)["unresolved"][0]["pin"] == "PB6"

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bad = root / "swapped"
        assert build(DEMO, bad, netlist=NETS / "swapped.net")["status"] == "blocked"
        assert not (bad / "generated").exists()
        diff = json.loads((bad / "netlist_diff.json").read_text(encoding="utf-8"))
        assert [d["endpoint"] for d in diff["differences"]] == ["U2-3", "U2-4"]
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
