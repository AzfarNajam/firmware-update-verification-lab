# Firmware Update Verification Lab

**Can a validly signed update still lose readings?** On an emulated ESP32-C3, immediate confirmation kept a firmware bug that reported 90 of 100 pulses. A 20-pulse health check caught that bug and restored release A in all ten tested pairs. A second fault began after pulse 50 and escaped both policies.

[Open the local browser model](demo/counter.html) · [90-second captioned replay](demo/walkthrough.mp4) · [Incident timeline](output/pdf/incident-timeline.pdf) · [Study report](docs/study.md) · [Results and controls](evidence/study-01/summary.md)

Open the HTML file from a local checkout. Choose a fault, clear the counter, then send pulses manually or run 100 at once. The lower panels link to measured UART logs. The [Arduino version](wokwi/) shares its C counter with the firmware. The browser models explain the behavior. Boot and rollback claims use the compiled ESP-IDF images in QEMU.

```mermaid
flowchart TD
    A[Confirmed A in ota_0] --> S{Select preloaded B}
    S -->|Invalid or below floor| A
    S -->|Accepted and restarted| B[Pending B in ota_1]
    B -->|P0 confirms first| C[Valid B]
    B -->|P1| D{Config and 20 pulses OK?}
    D -->|Pass| C
    D -->|Fail with eligible A| A
    B -->|Reset before confirmation| A
    A --> O[Observer compares 100 generated pulses]
    C --> O
```

### Replay the recorded experiment

From the repository root, use Python 3.12 or newer. Offline replay uses only the standard library. The source integrity test also needs Git and a checkout that includes the recorded study commit `d2c8346`.

```sh
python observe.py evidence/study-01
python -m unittest discover -s tests -p test_study.py -v
```

The observer checks the frozen trace file and log hashes, verifies the order of the 60 main trials and 10 controls, then regenerates the CSV and Markdown table. Two main timeouts are retained. The [separate four-run replay](evidence/supplement/) never replaces their outcomes. To inspect one matched pair, compare [main-17](evidence/study-01/logs/main-17.log) with [main-18](evidence/study-01/logs/main-18.log) and the fast3 trace in [protocol.json](protocol.json).

### Run the emulator on Windows

Virtual devices only. These settings provision virtual eFuses on first boot. Keep the fixtures away from physical boards. The private keys in the build cache are disposable. Never commit the keys or full flash/eFuse pairs.

The existing machine has an isolated SDK under the user's local temporary folder. To reinstall on Windows x64, use Git for Windows and a Python 3.12 executable. Run `./tools/setup.ps1 -Python C:\path\to\python.exe` once. The default cache is disposable. A custom space-free path can be passed with `-Base` to both PowerShell scripts.

```powershell
. .\tools\lab-env.ps1
# Build once for a fresh checkout. Skip when the matching images already exist.
python build_images.py --scratch "$Base\src"
python experiment.py smoke artifacts\smoke-local
python experiment.py full artifacts\study-local
python observe.py artifacts\study-local
```

Each run needs a new output directory name. One QEMU process runs at a time. The runner stops before the main study if the pilot fails. An unresolved main run remains in the table and sets a nonzero exit code. Use `python repeat_pairs.py artifacts/study-local artifacts/recheck-local` to repeat affected pairs while the matching local snapshots still exist. Snapshot hashes can differ across rebuilds because signatures and keys can change.

The SDK version is v5.5.2, the compiler is Espressif GCC 14.2.0 (20251107), CMake is 3.30.2, Ninja is 1.12.1, esptool is 4.14.0, psutil is 7.2.2 and Espressif QEMU is 9.2.2 (20250817). [Study details](docs/study.md) explain the reset workaround and measurement limits. The [CI workflow](.github/workflows/ci.yml) defines host verification, offline replay and a six-case emulator smoke job. [View the latest GitHub Actions runs](https://github.com/AzfarNajam/firmware-update-verification-lab/actions/workflows/ci.yml).

The captioned video and PDF can be rebuilt on Windows with `python tools/walkthrough.py` and `python tools/timeline.py` using Pillow, imageio-ffmpeg and ReportLab. They use the saved study logs.

## Original MCUboot host exercise

This host-side lab uses MCUboot imgtool and Ed25519 keys to show what image verification can establish. It signs a synthetic payload, checks it with a trusted public key and compares five outcomes from one local run.

```mermaid
flowchart LR
    P[Synthetic payload] --> S[Sign with manufacturer private key]
    S --> I[Signed image]
    I --> V[imgtool verify]
    K[Trusted manufacturer public key] --> V
    V --> R[Accept, reject or tool error]
```

## Threat model

Assume the verifier starts with an authentic manufacturer public key. The signing key stays with the manufacturer. The lab simulates payload tampering, a replacement signed with a different key and replay of an older trusted release. The hash-only control omits identity verification. A successfully verified old image demonstrates why preventing rollback requires a separate version policy backed by trusted device state. This experiment covers host tooling and synthetic bytes. Device boot, flashing, secure key storage and power-loss recovery are outside its scope.

## Reproduce

Use Python 3.14. Run `python -m venv .venv`, then activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on Linux.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python lab.py demo
```

Each run creates disposable keys, signed images and a detailed verification report under ignored `artifacts/`. The private keys are local test material. The integration test checks the exact one-byte alteration and distinguishes a missing image from a security rejection.

| Scenario | Observed |
| --- | --- |
| Trusted signed image | Accepted |
| One payload byte changed | Rejected |
| Replacement signed by an untrusted key | Rejected |
| Replacement checked without a trusted key | Accepted |
| Older trusted signed image | Accepted |

[Machine-generated result summary](demo/verification-summary.json)
