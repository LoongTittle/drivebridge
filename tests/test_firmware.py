import struct
import sys
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import check_board
from drivebridge.firmware import inspect_image, validate_profile
from drivebridge.parser import parse_project
from drivebridge.pipeline import build

FIXTURES = Path(__file__).parent / "fixtures"


def rejected(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("expected rejection")


def main():
    board = parse_project(FIXTURES / "RealDemo")
    validate_profile(board)
    board["components"][0]["pins"][0]["number"] = "25"
    assert any(f["check"] == "C9" for f in check_board(board)["findings"])
    rejected(validate_profile, board)
    board = parse_project(FIXTURES / "RealDemo")
    board["nets"].append({"name": "LED", "pins": [{"ref": "U1", "pin": "PA9"}]})
    rejected(validate_profile, board)
    with tempfile.TemporaryDirectory() as tmp:
        result = build(FIXTURES / "DemoSensor", Path(tmp) / "out", firmware=True)
        assert result["stage"] == "profile" and result["status"] == "blocked"
    elf = bytearray(52)
    elf[:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<HHI", elf, 16, 2, 40, 1)
    struct.pack_into("<I", elf, 24, 0x08000101)
    binary = struct.pack("<II", 0x20005000, 0x08000101) + bytes(512)
    assert inspect_image(binary, elf)["bytes"] == 520
    rejected(inspect_image, binary[:80], elf)
    rejected(inspect_image, binary + bytes(65536), elf)
    rejected(inspect_image, bytes(4) + binary[4:], elf)
    rejected(inspect_image, binary, bytes(52))
    print("test_firmware: ALL PASS")


if __name__ == "__main__":
    main()
