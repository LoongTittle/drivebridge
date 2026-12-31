"""Check the V2 recording, loopback preview and optional cross build."""
import http.client
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "live"


def main():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "F407 V2 已上板" in readme
    assert "真机在环联调计划中" not in readme and "尚未上真板" not in readme
    app = runpy.run_path(str(LIVE / "live.py"))
    handler = app["Handler"]
    with app["ThreadingHTTPServer"](("127.0.0.1", 0), handler) as server:
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)

            def get(path, status=200):
                conn.request("GET", path)
                response = conn.getresponse()
                assert response.status == status, path
                return response.read()

            for path, name in app["assets"].items():
                assert get(path) == (LIVE / name).read_bytes()
            assert not json.loads(get("/data"))["connected"]
            get("/data?after=bad", 400)
            get("/live.py", 404)
            rows = json.loads(get("/sample.json"))
            assert len(rows) == 1200 and 29900 <= rows[-1]["t"] <= 30100
            for i, row in enumerate(rows):
                assert row["seq"] == rows[0]["seq"] + i and row["status"] == 0
                assert len(row["accel_mg"]) == len(row["gyro_mdps"]) == 3
                assert not i or row["t"] >= rows[i-1]["t"]
        finally:
            conn.close()
            server.shutdown()
            thread.join()
    print("V2 preview and 1200 samples: PASS")
    if shutil.which("arm-none-eabi-gcc"):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, str(ROOT / "firmware/f407-v2/build.py"), out],
                           check=True)
    else:
        print("V2 cross build skipped (missing arm-none-eabi-gcc)")


if __name__ == "__main__":
    main()
