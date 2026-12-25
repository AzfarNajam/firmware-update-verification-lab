# Windows x64, Git for Windows and a Python 3.12 executable.
param([string]$Python = "python", [string]$Base = "$HOME\AppData\Local\Temp\pulse-idf552")
$ErrorActionPreference = "Stop"
if ($Base -match '\s') {throw "Choose a lab path without spaces."}
if ((& $Python -c "import sys;print(sys.version_info[:2])") -ne "(3, 12)") {throw "Pass -Python with a Python 3.12 executable."}
$env:IDF_PATH = "$Base\idf"
$env:IDF_TOOLS_PATH = "$Base\tools"
$env:PATH += ";$env:ProgramFiles\Git\mingw64\bin"
if (!(Test-Path "$env:IDF_PATH\tools\idf_tools.py")) {
    git -c core.longpaths=true clone --branch v5.5.2 --depth 1 --shallow-submodules --recursive --jobs 3 https://github.com/espressif/esp-idf.git "$env:IDF_PATH"
    if ($LASTEXITCODE) {throw "SDK clone failed"}
}
if ((git -C "$env:IDF_PATH" rev-parse HEAD) -ne "30aaf64524299d3bde422ca9a2848090d1bc5d0f") {throw "Unexpected SDK revision"}
& $Python "$env:IDF_PATH\tools\idf_tools.py" install riscv32-esp-elf cmake ninja esp-rom-elfs qemu-riscv32
if ($LASTEXITCODE) {throw "SDK tool setup failed"}
& $Python "$env:IDF_PATH\tools\idf_tools.py" install-python-env
if ($LASTEXITCODE) {throw "SDK venv setup failed"}
. "$PSScriptRoot\lab-env.ps1" -Base $Base
python -m pip install psutil==7.2.2
if ($LASTEXITCODE) {throw "psutil setup failed"}
qemu-system-riscv32 --version
