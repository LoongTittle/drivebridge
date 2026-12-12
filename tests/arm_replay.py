"""Run the linked Thumb image from its vectors. Only MMIO is simulated."""
import json
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from drivebridge.telemetry import assess

SCL, SDA = 64, 128
BSRR, IDR = 0x40010C10, 0x40010C08
SR, DR, TICK = 0x40013800, 0x40013804, 0xE000E018


class Peripheral:
    """BME280 register model driven by PB6/PB7 edges, not driver callbacks."""
    def __init__(self):
        self.levels = SCL | SDA
        self.pull_low = False
        self.active = False
        self.reg = 0
        self.memory = {0xD0: 0x60, 0xF3: 0, 0xA1: 75}
        for base, values in [(0x88, [112, 107, 67, 103, 24, 252]),
                             (0xE1, [106, 1, 0, 20, 37, 3, 30]),
                             (0xFA, [126, 237, 0, 117, 48])]:
            self.memory.update({base+i: value for i, value in enumerate(values)})
        self.writes = []
        self.frames = []
        self.serial = bytearray()
        self.ticks = 0

    def gpio(self, value):
        old = self.levels
        self.levels = (old | value) & ~(value >> 16) & (SCL | SDA)
        if old & SCL and self.levels & SCL and (old ^ self.levels) & SDA:
            self.active = not bool(self.levels & SDA)
            self.phase, self.index, self.byte = "address", 0, 0
            self.pull_low = False
            return
        if not self.active:
            return
        if not self.levels & SCL:
            self.pull_low = False
            return
        if old & SCL:
            return
        bit = int(bool(self.levels & SDA))
        if self.index < 8:
            if self.phase == "read":
                self.pull_low = not bool(self.memory[self.reg] & (128 >> self.index))
            else:
                self.byte = self.byte * 2 + bit
            self.index += 1
            return

        # Ninth rising edge: sensor ACK on writes, master ACK/NACK on reads.
        if self.phase == "read":
            self.reg += 1
            if bit:
                self.active = False
        elif self.phase == "address":
            # Disconnect the sensor for the entire second sampling period.
            self.pull_low = self.byte >> 1 == 0x76 and len(self.frames) != 1
            self.phase = "read" if self.byte & 1 else "register"
        elif self.phase == "register":
            self.reg = self.byte
            self.phase = "write"
            self.pull_low = True
        else:
            self.writes.append((self.reg, self.byte))
            self.pull_low = True
        self.index = self.byte = 0

    def write(self, cpu, access, address, size, value, data):
        if address == BSRR:
            self.gpio(value)
        elif address == DR:
            self.serial.append(value & 255)
            if value == 10:
                self.frames.append(self.serial.decode("ascii").strip())
                print(self.frames[-1], flush=True)
                self.serial.clear()
                if len(self.frames) == 5:
                    cpu.emu_stop()

    def read(self, cpu, access, address, size, value, data):
        if address == TICK:
            # Accelerate busy waits. This deliberately makes no real-time claim.
            self.ticks = (self.ticks - 10000) & 0xFFFFFF
            result = self.ticks
        elif address == IDR:
            result = self.levels & (~SDA if self.pull_low else 0xFFFF)
        elif address == SR:
            result = 128
        else:
            return
        cpu.mem_write(address, struct.pack("<I", result))


def main(path):
    image = path.read_bytes()
    stack, entry = struct.unpack_from("<II", image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    cpu.mem_map(0x08000000, 65536)
    cpu.mem_map(0x20000000, 20480)
    cpu.mem_map(0x40010000, 0x12000)
    cpu.mem_map(0xE000E000, 4096)
    cpu.mem_write(0x08000000, image)
    cpu.reg_write(UC_ARM_REG_SP, stack)
    hw = Peripheral()
    cpu.hook_add(UC_HOOK_MEM_WRITE, hw.write, begin=0x40010000, end=0x40021FFF)
    for address in (IDR, SR, TICK):
        cpu.hook_add(UC_HOOK_MEM_READ, hw.read, begin=address, end=address + 3)
    cpu.emu_start(entry, 0x08010000, timeout=15000000, count=5000000)
    path.with_name("emulated.jsonl").write_text("\n".join(hw.frames) + "\n", encoding="utf-8")
    result = assess(hw.frames, recovery=True, minimum=5)
    print(result)
    assert result["status"] == "pass" and result["fault_frames"] == 1
    assert hw.writes == [(0xF2, 1), (0xF4, 0x21)] * 4, hw.writes
    assert cpu.mem_read(0x40013808, 4) == struct.pack("<I", 833)
    for i, line in enumerate(hw.frames):
        frame = json.loads(line)
        if i == 1:
            assert frame["status"] == 1 and frame["attempts"] == 3
        else:
            assert frame["temperature_centi_c"] == 2508 and frame["humidity_centi_pct"] == 5073


if __name__ == "__main__":
    main(Path(sys.argv[1]))
