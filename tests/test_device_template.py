"""E5 器件适配模板校验门：现有知识库与模板全过，注入坏条目逐类被拦。
状态：已跑通（结构校验），不证明引脚映射属实，更非板级验证。"""
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from drivebridge.device_template import (  # noqa: E402
    DEVICES_PATH, TEMPLATE_PATH, load_and_validate, validate_device, validate_devices)

# 现有 8 条与模板两条示例都必须过门
assert load_and_validate(DEVICES_PATH) == [], load_and_validate(DEVICES_PATH)
assert load_and_validate(TEMPLATE_PATH) == [], load_and_validate(TEMPLATE_PATH)
devices = json.loads(DEVICES_PATH.read_text(encoding="utf-8"))["devices"]
assert len(devices) == 8
mcu = next(d for d in devices if d["core"])
peripheral = next(d for d in devices if not d["core"])

def expect(entry, keyword):
    problems = validate_device(entry)
    assert any(keyword in p for p in problems), (keyword, problems)

bad = copy.deepcopy(mcu); del bad["source"]; expect(bad, "缺字段 source")
bad = copy.deepcopy(mcu); bad["confidence"] = "guessed"; expect(bad, "confidence")
bad = copy.deepcopy(mcu); bad["clock_mhz"] = None; expect(bad, "clock_mhz")
bad = copy.deepcopy(peripheral); bad["flash_kb"] = 64; expect(bad, "外设的 flash_kb")
bad = copy.deepcopy(mcu); bad["io_voltage_v"] = 12; expect(bad, "io_voltage_v")
bad = copy.deepcopy(mcu); bad["interfaces"][0]["bus"] = "I3C"; expect(bad, "未知总线")
bad = copy.deepcopy(mcu); bad["interfaces"][0]["signals"] = {"scl": "PB6"}; expect(bad, "信号名")
bad = copy.deepcopy(mcu); bad["interfaces"] = []; expect(bad, "interfaces")
dup = {"devices": [copy.deepcopy(mcu), copy.deepcopy(mcu)]}
assert any("重复" in p for p in validate_devices(dup))

# CLI：默认文件退出码 0，坏文件退出码 1
ok = subprocess.run([sys.executable, "-X", "utf8", "tools/validate_device.py"],
                    cwd=ROOT, capture_output=True, text=True)
assert ok.returncode == 0 and "过校验门" in ok.stdout, ok.stdout
print("test_device_template 通过：8 条现有器件+模板过门，8 类坏条目被拦（结构校验，非板级验证）")
