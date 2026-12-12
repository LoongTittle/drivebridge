"""同坐标、同图元 ID 的两页不能因几何重合而短接。"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.parser import parse_project


def main():
    original = next((Path(__file__).parent / "fixtures/RealDemo").rglob("*.esch2"))
    page = original.read_text(encoding="utf-8").replace('"startX":80', '"startX":60')
    second = (page.replace("page-0001", "page-0002").replace('"U1"', '"U3"')
              .replace('"U2"', '"U4"').replace("I2C1_SCL", "I2C2_SCL"))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "test.eprj3").touch()
        (root / "a.esch2").write_text(page, encoding="utf-8")
        (root / "b.esch2").write_text(second, encoding="utf-8")
        board = parse_project(root)
        assert board["stats"]["unconnected_pins"] == 0
        nets = {n["name"]: sorted(p["ref"] for p in n["pins"]) for n in board["nets"]}
        assert nets == {"I2C1_SCL": ["U1", "U2"], "I2C2_SCL": ["U3", "U4"],
                        "I2C1_SDA": ["U1", "U2", "U3", "U4"]}, nets
        (root / "b.esch2").write_text(second.replace('"startY":100', '"startY":110'),
                                      encoding="utf-8")
        try:
            parse_project(root)
        except ValueError as exc:
            assert "冲突网络名" in str(exc)
        else:
            raise AssertionError("同一导线存在两个名称时应报错")
    print("test_pages: ALL PASS")


if __name__ == "__main__":
    main()
