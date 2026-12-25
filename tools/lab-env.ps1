# Dot-source this for the local Windows setup. No machine-wide changes.
param([string]$Base = "$HOME\AppData\Local\Temp\pulse-idf552")
$env:IDF_PATH = "$Base\idf"
$env:IDF_TOOLS_PATH = "$Base\tools"
$env:IDF_PYTHON_ENV_PATH = "$Base\tools\python_env\idf5.5_py3.12_env"
$env:ESP_ROM_ELF_DIR = "$Base\tools\tools\esp-rom-elfs\20241011"
$env:IDF_TARGET = "esp32c3"
$env:IDF_COMPONENT_MANAGER = "0"
$env:PYTHONUTF8 = "1"
$env:Path = (@(
    "$env:IDF_PYTHON_ENV_PATH\Scripts"
    "$Base\tools\tools\riscv32-esp-elf\esp-14.2.0_20251107\riscv32-esp-elf\bin"
    "$Base\tools\tools\cmake\3.30.2\bin"
    "$Base\tools\tools\ninja\1.12.1"
    "$Base\qemu\bin"
    "$Base\tools\tools\qemu-riscv32\esp_develop_9.2.2_20250817\qemu\bin"
    "$env:ProgramFiles\Git\mingw64\bin"
    $env:Path
) -join ";")

