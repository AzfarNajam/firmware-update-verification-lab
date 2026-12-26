"""Headless ESP32-C3. Never open a serial port or connect to a physical device."""
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import time

from build_images import IMAGES

FLASH, FUSES = "flash.bin", "efuse.bin"
RESET = ["none", "after_select", "before_confirm", "after_confirm"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pair(folder):
    return {f: sha(folder / f) for f in (FLASH, FUSES)}


def preload(folder, offset, maximum, data):
    if len(data) > maximum:
        raise ValueError(f"overflow at {offset:#x}")
    with (folder / FLASH).open("r+b") as flash:
        flash.seek(offset)
        flash.write(data)


def provision(folder):
    folder.mkdir(parents=True)
    (folder / FLASH).write_bytes(b"\xff" * 0x400000)
    # Matches default_efuse for esp32c3 revision 0.3 in IDF 5.5.2 qemu_ext.py.
    efuse = bytearray(1024)
    efuse[38] = 0x0c
    (folder / FUSES).write_bytes(efuse)
    for offset, size, name in [(0, 0x10000, "bootloader"), (0x10000, 4096, "partitions"),
                               (0x11000, 8192, "otadata"), (0x20000, 0x1e0000, "A")]:
        preload(folder, offset, size, (IMAGES / (name + ".bin")).read_bytes())


def stage(seed, folder, fixture, policy, reset, gaps, limit):
    folder.mkdir(parents=True)
    for filename in (FLASH, FUSES):
        shutil.copyfile(seed / filename, folder / filename)
    if not 1 <= len(gaps) <= 100:
        raise ValueError("trace length outside 1..100")
    trace = struct.pack("<IBBBBI100H", 0x504c5345, int(policy[1]), RESET.index(reset),
                        len(gaps), 0, limit, *gaps, *([0] * (100 - len(gaps))))
    preload(folder, 0x13000, 4096, trace)
    preload(folder, 0x200000, 0x1e0000, (IMAGES / (fixture + ".bin")).read_bytes())


def launch(folder: Path, log: Path, stop="window", timeout=25):
    """Treat a guest reboot as a power cycle using the same two backing files."""
    started = time.perf_counter()
    stats = dict(status="reset_limit", peak_rss=0, cpu_s=0, events_ms=[], resets=[])
    with log.open("wb") as stream:
        for index in range(4):
            part = folder / f"{log.stem}-{index}.uart"
            step = boot(folder, part, stop, timeout, started)
            raw = part.read_bytes()
            stream.write(raw)
            stats["peak_rss"] = max(stats["peak_rss"], step["peak_rss"])
            stats["cpu_s"] += step["cpu_s"]
            stats["events_ms"].extend(step["events_ms"])
            if step["status"] != "restart":
                stats["status"] = step["status"]
                break
            if not any(flag in raw for flag in (b"LAB selection rc=ESP_OK", b"LAB reset ",
                                                 b"LAB revert ", b"LAB api action=seed ")):
                stats["status"] = "unexpected_reset"
                break
            stats["resets"].append(pair(folder))
            stream.write(b"\n--- QEMU guest reset, reopen flash and eFuse ---\n")
    stats["elapsed_ms"] = round(1000 * (time.perf_counter() - started), 2)
    return stats


def boot(folder, log, stop, timeout, started):
    """Timestamp complete UART records on the observer's wall clock."""
    import psutil
    cmd = ["qemu-system-riscv32", "-M", "esp32c3", "-no-reboot", "-display", "none", "-monitor", "none",
           "-serial", f"file:{log.name}", "-nic", "none", "-drive", f"file={FLASH},if=mtd,format=raw",
           "-drive", f"file={FUSES},if=none,format=raw,id=efuse",
           "-global", "driver=nvram.esp32c3.efuse,property=drive,value=efuse",
           "-global", "driver=timer.esp32c3.timg,property=wdt_disable,value=true"]
    stats = dict(status="timeout", peak_rss=0, cpu_s=0, events_ms=[])
    # Give the UART its own file so a closed stdin cannot disconnect guest output.
    # The reader may start before QEMU creates the file.
    log.write_bytes(b"")
    diagnostics = log.with_suffix(".qemu")
    with diagnostics.open("wb") as stream, subprocess.Popen(cmd, cwd=folder, stdout=stream,
            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL) as p:
        try:
            proc = psutil.Process(p.pid)
            with log.open("rb") as reader:
                buf = b""
                while time.perf_counter() - started < timeout:
                    exited = p.poll()
                    buf += reader.read()
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if b"LAB " in line:
                            stats["events_ms"].append(round(1000 * (time.perf_counter() - started), 2))
                            if b"LAB " + stop.encode() + b" " in line:
                                stats["status"] = "ok"
                            if b"LAB error " in line:
                                stats["status"] = "firmware_error"
                    if exited is not None:
                        stats["status"] = "restart" if exited == 0 else "emulator_exit"
                        break
                    if stats["status"] != "timeout":
                        break
                    stats["peak_rss"] = max(stats["peak_rss"], proc.memory_info().rss)
                    cpu = proc.cpu_times()
                    stats["cpu_s"] = round(cpu.user + cpu.system, 4)
                    time.sleep(.005)
        except psutil.NoSuchProcess:
            stats["status"] = "restart" if p.wait(timeout=2) == 0 else "emulator_exit"
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=5)
    if stats["status"] not in ("ok", "restart"):
        with log.open("ab") as stream:
            stream.write(b"\n--- QEMU diagnostics ---\n" + diagnostics.read_bytes()[-4096:])
    missing = sum(line.startswith(b"LAB ") for line in log.read_bytes().splitlines()) - len(stats["events_ms"])
    stats["events_ms"].extend([round(1000 * (time.perf_counter() - started), 2)] * missing)
    return stats
