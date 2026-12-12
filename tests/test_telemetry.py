import os
from pathlib import Path
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.telemetry import assess, capture


def main():
    rows = (Path(__file__).parent / "fixtures/recovery.jsonl").read_text().splitlines()
    report = assess(rows, True)
    assert report["status"] == "pass"
    assert report["valid_before_first_loss"] == 1 and report["consecutive_final"] == 3
    assert assess(rows)["status"] == "fail"
    assert assess(rows[2:])["status"] == "pass"
    assert assess(rows[2:], True)["status"] == "fail"
    for bad in [[], rows[:-1], rows[:1] + rows[2:], rows + ["junk"],
                rows + [rows[-1]], [r.replace("5073", "10001") for r in rows],
                [r.replace("118", "119") if i else r for i, r in enumerate(rows)]]:
        assert assess(bad, True)["status"] == "fail"
    if os.name == "posix":
        import pty
        import termios
        master, slave = pty.openpty()
        before = termios.tcgetattr(slave)
        payload = ("partial\r\n" + "\r\n".join(rows) + "\r\n").encode()
        sender = threading.Timer(0.15, os.write, args=(master, payload))
        sender.start()
        try:
            assert capture(Path(os.ttyname(slave)), 5, 2) == rows
            assert before == termios.tcgetattr(slave)
        finally:
            sender.join()
            os.close(master)
            os.close(slave)
    print("test_telemetry: ALL PASS")


if __name__ == "__main__":
    main()
