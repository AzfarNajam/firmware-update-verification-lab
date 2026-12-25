"""Build the signed fixtures in a private, space-free ESP-IDF scratch directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
IMAGES = ROOT / "artifacts/images"
RELEASES = {"A": "HEALTHY", "healthy": "HEALTHY", "silent": "SILENT",
            "delayed": "DELAYED", "older": "HEALTHY", "below": "HEALTHY"}


def source_hash():
    h = hashlib.sha256()
    for path in sorted([ROOT / "wokwi/pulse.h", ROOT / "build_images.py",
                        ROOT / "firmware/sdkconfig.defaults", ROOT / "firmware/partitions.csv",
                        ROOT / "firmware/CMakeLists.txt", *list((ROOT / "firmware/main").glob("*.*"))]):
        h.update(path.relative_to(ROOT).as_posix().encode())
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def build(scratch, smoke=False):
    sdk = Path(os.environ["IDF_PATH"])
    os.environ.update(IDF_TARGET="esp32c3", IDF_COMPONENT_MANAGER="0")
    src = scratch / "firmware"
    if " " in str(scratch):
        raise ValueError("Choose a space-free temporary directory for ESP-IDF")
    shutil.copytree(ROOT / "firmware", src, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("build", "*.pem", "sdkconfig", "sdkconfig.old"))
    (scratch / "wokwi").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "wokwi/pulse.h", scratch / "wokwi/pulse.h")
    IMAGES.mkdir(exist_ok=True, parents=True)

    def call(*args):
        subprocess.run(args, cwd=src, check=True)

    def secure(*args):
        call(sys.executable, "-m", "espsecure", *args)

    for name in ("lab.pem", "other.pem"):
        if not (src / name).exists():
            secure("generate_signing_key", "--version", "2", name)
    out = src / "build"
    config = src / "sdkconfig"
    if config.exists() and "CONFIG_BOOTLOADER_APP_SECURE_VERSION=0\n" in config.read_text():
        config.write_text(config.read_text().replace("APP_SECURE_VERSION=0", "APP_SECURE_VERSION=1"))
    call(sys.executable, sdk / "tools/idf.py", "-DIDF_TARGET=esp32c3", "reconfigure")
    generated = {}
    for name, fault in RELEASES.items():
        if smoke and name in ("older", "below"):
            continue
        if name == "below":
            config.write_text(config.read_text().replace("APP_SECURE_VERSION=1", "APP_SECURE_VERSION=0"))
            call(sys.executable, sdk / "tools/idf.py", "reconfigure")
        version = {"A": "1.0", "older": "0.9", "below": "0.8"}.get(name, "2.0")
        (src / "main/release.h").write_text(
            f'#define RELEASE "{name}"\n#define FAULT {fault}\n'
            f'#undef PROJECT_VER\n#define PROJECT_VER "{version}-{name}"\n')
        call("ninja", "-C", "build", "-j", "3", "bootloader", "all")
        image = (out / "meter.bin").read_bytes()
        if image[48:80].split(b"\0")[0] != f"{version}-{name}".encode():
            raise ValueError(f"{name} descriptor mismatch")
        if len(image) > 0x1e0000 or int.from_bytes(image[36:40], "little") != int(name != "below"):
            raise ValueError(f"{name} size or security version mismatch")
        if name == "A":
            for setting in ("SECURE_BOOT_V2_ENABLED", "BOOTLOADER_APP_ANTI_ROLLBACK",
                            "BOOTLOADER_APP_ROLLBACK_ENABLE"):
                if f"CONFIG_{setting}=y" not in config.read_text():
                    raise RuntimeError(setting)
            generated["bootloader"] = (out / "bootloader/bootloader.bin").read_bytes()
            generated["partitions"] = (out / "partition_table/partition-table.bin").read_bytes()
            generated["otadata"] = (out / "ota_data_initial.bin").read_bytes()
            shutil.copyfile(config, IMAGES / "sdkconfig")
            for label in ("bootloader", "partitions", "otadata", "A"):
                (IMAGES / (label + ".bin")).write_bytes(image if label == "A" else generated[label])
        generated[name] = image
        if name == "healthy":
            bad = bytearray(image)
            bad[0x1100] ^= 1
            generated["altered"] = bytes(bad)
            (src / "payload.bin").write_bytes(image[:-4096])
            secure("sign_data", "--version", "2", "--keyfile", "other.pem", "-o",
                   "wrong.bin", "payload.bin")
            generated["wrong"] = (src / "wrong.bin").read_bytes()
            if generated["wrong"][:-4096] != image[:-4096]:
                raise ValueError("wrong signer control must preserve the payload")
    for name, data in generated.items():
        (IMAGES / (name + ".bin")).write_bytes(data)
    meta = {"source": source_hash(), "idf": subprocess.check_output(
        ["git", "-C", sdk, "rev-parse", "HEAD"], text=True).strip(),
        "sha256": {k: hashlib.sha256(v).hexdigest() for k, v in generated.items()}}
    (IMAGES / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, help="dedicated lab build cache without spaces")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    build((args.scratch or Path(tempfile.mkdtemp(prefix="meter-"))).resolve(), args.smoke)
