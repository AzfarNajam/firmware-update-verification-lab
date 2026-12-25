# When should a pulse counter confirm an update?

**Result.** Immediate confirmation made all 20 completed defective candidates permanent. The health gate confirmed 9 of 19 completed defective candidates. All nine had the delayed fault. A twentieth gated attempt timed out with the outcome unresolved. The difference comes entirely from the every-tenth-pulse fault.

These are deliberately chosen fixtures and synthetic inputs. They measure behavior in this experiment. They do not estimate a fleet failure rate.

## Evidence

| Fault | P0 immediate | P1 health gate | Paired reading difference |
|---|---|---|---|
| Healthy | 10/10 confirmed, 100 readings | 9/9 confirmed, 100 readings, 1 timeout | 0 in 9 complete pairs |
| Silent | 10/10 confirmed, 90 readings | 10/10 reverted to A, 100 readings | +10 per pair in all 10 pairs |
| Delayed | 10/10 confirmed, 95 readings | 9/9 confirmed, 95 readings, 1 timeout | 0 in 9 complete pairs |

P0 and P1 lost 150 and 45 readings across their respective completed windows. For a like-for-like comparison, use the 28 complete pairs. P1 recovered 100 readings across those pairs. No healthy candidate reverted in the completed main trials. During the interruption controls, both healthy pending images reverted after a reset before confirmation.

For the silent fault, P1 took **1,563.5 ms** from the selection attempt to the end of the first correct window (range 1,043.9–1,752.2 ms). P0 never produced a correct window during observation. The median paired increase in time to service readiness was 777.7 ms. On healthy builds the median increase was 13.4 ms, with differences from -38.2 to 78.9 ms. Host scheduling, UART polling and starting a new emulator process contribute to these times. They cannot isolate the cost of the 20 increments.

[Generated comparison and controls](../evidence/study-01/summary.md) · [Trial table](../evidence/study-01/results.csv) · [Timing and snapshot hashes](../evidence/study-01/inventory.jsonl) · [Environment and image hashes](../evidence/study-01/environment.json) · [Resolved settings](../evidence/study-01/sdkconfig)

## What ran

1. ESP-IDF 5.5.2 compiled RISC-V code for ESP32-C3 revision 0.3. The 4 MiB flash contains a signed bootloader, custom partition table, OTA data, input and marker sectors, and two 1,966,080-byte slots. Each signed app occupied 266,240 bytes. The SDK created disposable RSA-3072 lab keys on the workstation. Keys and whole flash/eFuse pairs stay outside Git.
2. On blank virtual state, the bootloader provisioned Secure Boot V2 and A ran as valid. A wrote a marker. A second launch read it back with security version 1 and floor 1. The floor controls started from another freshly provisioned pair. The two seeds were byte-identical.
3. Each trial cloned its seed. The host wrote a candidate and the trace into the copy. A consumed the marker once, called `esp_ota_set_boot_partition` and logged the result. Preloading skips network transfer. Selection checks the candidate. A successful selection leads to another signature check during boot. The [cold launch](../evidence/study-01/logs/confirmed-cold.log) also shows the healthy confirmed B in ota_1.
4. Both policies load the trace header and report startup state first. P0 confirms at the first policy decision and then runs diagnostics. P1 rereads the configuration and counts 20 generated events in isolated state before deciding. Each service window starts with a fresh counter. Silent drops every tenth event. Delayed drops events 60, 70, 80, 90 and 100. The observer derives ground truth from the trace length and checks the final build, slot, OTA state, returned codes and pulse total.
5. The 16-case pilot used a generous 100 ms diagnostic allowance. The maximum measured diagnostic was 532 microseconds. The predefined rule rounds ten times the maximum up to whole milliseconds with a 10 ms minimum. A second pilot at **10 ms** reproduced all 16 decisions. Only then did the runner execute the frozen order of 30 pairs and 10 separate controls. Each pair shares the input and binaries, with policy order randomized by a fixed seed. The only intentional input difference within a pair is the policy field.
6. Each run observes one service window. A wrong total is censored at the end of that window. A timeout is unresolved. A failed launch, missing boot or missing return code cannot establish an update rejection. Across the 60 main trials, summed process wall time was 123.75 seconds, sampled QEMU CPU time was about 178.72 CPU seconds and peak sampled resident memory was 35.6 MiB. CPU and memory figures exclude the compiler and Python observer.

## Controls and unresolved runs

| Evidence | Observation | Interpretation |
|---|---|---|
| [One byte changed](../evidence/study-01/logs/controls-07.log) | Checksum failed during selection. A counted 100. | Corruption was caught before a signature verdict. |
| [Different signer](../evidence/study-01/logs/controls-08.log) | Image hash passed, signature failed. A counted 100. | Explicit rejection of an intact untrusted candidate. |
| [Below floor](../evidence/study-01/logs/controls-09.log) | Version 0 failed selection with ESP_ERR_OTA_SMALL_SEC_VER. | Floor 1 excluded this signed image. |
| [Older at floor](../evidence/study-01/logs/controls-10.log) | 0.9-older at security version 1 ran and counted 100. | Release age and security eligibility differ. |
| [After selection](../evidence/study-01/logs/controls-02.log) | Healthy B entered pending verification and confirmed. | This exercises the normal durable selection boundary. It does not simulate a torn flash write. |
| [Before confirmation](../evidence/study-01/logs/controls-04.log) | A returned after pending B reset. | An interruption can discard a healthy release. |
| [After confirmation](../evidence/study-01/logs/controls-06.log) | Valid B persisted and counted 100. | The reset occurred after confirmation. The P0 interruption pre-empts its later diagnostic. |

**Two interrupted observations.** [main-04](../evidence/study-01/logs/main-04.log) stops after signature verification, before the selection result. [main-23](../evidence/study-01/logs/main-23.log) stops after a passing diagnostic, before a confirmation result. Both reached the 25-second wall limit. Their cause remains unknown. [Supplementary reruns](../evidence/supplement/inventory.jsonl) repeated the exact starting pairs for healthy fast3 and delayed fast2. Both policies confirmed on replay and served 100 and 95 respectively. These four runs stay outside the primary estimates.

**Reset limitation.** Two initial in-process warm restart probes on Espressif QEMU builds 20250817 and 20260417 hit the same emulated GDMA assertion. [Preflight records](../evidence/preflight/) preserve both failures. The measured protocol uses the 20250817 build with `-no-reboot`. A guest reboot exits QEMU. The observer opens the same two backing files in a new process and records their hashes at each boundary. All subsequent launches see a power-on reset. Timing and volatile state therefore differ from an uninterrupted warm restart.

## Operator checklist

- Check whether selection succeeded. Distinguish invalid image, low security version, interruption and timeout. Preserve UART, both file hashes, release ID and trace before retrying.
- Verify a pending boot, then a confirmed slot or a verified return to A. An eligible fallback must be bootable, trusted and at or above the floor. If there is no eligible fallback, classify that separately and hold the release. This experiment kept A eligible.
- Compare a clean service window with independent input. Hold a release on mismatch. Investigate repeated reversions by release and reset point. In this lab the delayed fault needs an external check beyond event 50.
- For an application-support handoff, reconcile expected and recorded totals, separate availability from data quality, preserve the incident sequence and verify recovery with a new transaction window. This uses fictional sensor data throughout.

## Scope and related work

Assume a trusted signing service and initial boot chain. A compromised trusted signer or malicious firmware could falsify the UART and the self-test. A host-supplied input and separate observer help with accidental defects. They cannot prove the integrity of a malicious device. The pulse delays exercise a synchronous function in software. They do not model interrupt saturation, mains equipment, live billing, physical timing or network delivery.

| Source | Fault or decision | Platform | Relevant evidence |
|---|---|---|---|
| [RFC 9019, section 4](https://www.rfc-editor.org/rfc/rfc9019.html#section-4) | Invalid invocation and recovery strategy | IoT architecture | Roles and recovery choices |
| [ASSURED](https://arxiv.org/abs/1807.05002) | Manufacturer authorization and operator policy | HYDRA and TrustZone-M prototypes | End-to-end authorization and update overhead |
| [MCUboot design](https://docs.mcuboot.com/design.html#downgrade-prevention) | Version and trusted security counters | MCUboot targets | Eligibility rules and downgrade controls |
| [Espressif OTA](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/system/ota.html) and [pinned code](https://github.com/espressif/esp-idf/blob/30aaf64524299d3bde422ca9a2848090d1bc5d0f/components/app_update/esp_ota_ops.c) | Pending trial, app diagnosis and rollback | ESP32-C3 | OTA state and return codes |
| [Secure Boot V2](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32c3/security/secure-boot-v2.html) and [QEMU](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-guides/tools/qemu.html) | Image authorization and virtual persistent state | ESP32-C3 | Trusted key and boot verification |
| This experiment | A correctly signed release silently loses data | ESP32-C3 QEMU | Confirmed defects, service error, interruption and recovery time |

A possible follow-up would compare different diagnostic lengths on unseen defects and measure the cost of an independent monitor. Novelty, peer replication, physical testing, a higher floor that makes A ineligible and a second device family remain open.
