"""Replay UART evidence offline. Only the frozen host trace supplies the expected total."""
import csv
import json
from pathlib import Path
from statistics import median
import sys

from emulator import sha
from build_images import ROOT


def parse(log):
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("LAB "):
            parts = line.split()
            yield parts[1], dict(item.split("=", 1) for item in parts[2:])


def evaluate(record, log, plan):
    fixture, policy, reset = (record[k] for k in ("fixture", "policy", "reset"))
    expected = len(plan["traces"][record["trace"]])
    row = {k: record.get(k) for k in ("id", "group", "fixture", "trace", "policy", "reset",
                                       "limit_us", "elapsed_ms", "cpu_s", "peak_rss", "log_sha256")}
    row.update(expected=expected, observed=None, loss=None, confirmed=False, decision="unknown",
               final_build="", slot="", floor=None, test_us=None, startup_ms=None, correct_ms=None,
               error="", selection="")
    if record["status"] != "ok":
        row["error"] = record["status"]
        return row

    def check(ok, message):
        if not ok:
            raise ValueError(message)

    try:
        events = list(parse(log))
        times = record["events_ms"]
        check(len(events) == len(times), "timestamp_mismatch")
        keys = [k for k, v in events]

        def one(key):
            check(keys.count(key) == 1, f"missing_or_duplicate_{key}")
            return events[keys.index(key)][1]

        boots = [v for k, v in events if k == "boot"]
        check(boots[0]["build"] == "A" and boots[0]["slot"] == "ota_0" and
              boots[0]["state"] == "2" and boots[0]["marker"] == "abcdef01", "invalid_seed")
        check(all(b["secure"] == "1" and b["floor"] == "1" and b["sec"] == "1"
                  and b["rc"] == "ESP_OK" for b in boots), "boot_evidence")
        check(all(v["rc"] == "ESP_OK" for k, v in events if k == "api"), "api_failure")
        check(one("attempt") == dict(policy=policy, target="ota_1"), "wrong_policy_or_target")
        if reset != "none":
            check(one("reset")["point"] == reset, "missing_reset")
        else:
            check("reset" not in keys, "unexpected_reset")
        rc = one("selection")["rc"]
        window = one("window")
        ready = one("ready")
        count = int(window["count"])
        start = times[keys.index("attempt")]
        row.update(observed=count, loss=expected-count, final_build=window["build"],
                   slot=window["slot"], floor=int(window["floor"]), selection=rc,
                   startup_ms=round(times[keys.index("ready")] - start, 2),
                   confirmed="confirmed" in keys)
        check(keys.index("attempt") < keys.index("selection") < keys.index("ready") <
              keys.index("window"), "event_order")
        check(window["state"] == "2" and row["floor"] == 1 and
              window["build"] == ready["build"] == boots[-1]["build"] and
              window["slot"] == boots[-1]["slot"] and int(window["seen"]) == expected,
              "unverified_service")
        if count == expected:
            row["correct_ms"] = round(times[keys.index("window")] - start, 2)
        if rc != "ESP_OK":
            check(rc in ("ESP_ERR_OTA_VALIDATE_FAILED", "ESP_ERR_OTA_SMALL_SEC_VER"),
                  "selection_error")
            check(len(boots) == 1 and not row["confirmed"], "rejected_image_ran")
            row["decision"] = "blocked_floor" if rc.endswith("SMALL_SEC_VER") else "rejected"
        else:
            check(boots[1]["slot"] == "ota_1" and boots[1]["build"] == fixture
                  and boots[1]["state"] == "1", "missing_pending_boot")
            if row["confirmed"]:
                check(one("confirmed")["floor"] == "1" and
                      any(k == "api" and v["action"] == "confirm" for k, v in events),
                      "confirmation_evidence")
                check(row["final_build"] == fixture and row["slot"] == "ota_1", "lost_confirmation")
                row["decision"] = "confirmed"
            else:
                check(len(boots) == 3 and boots[-1]["state"] == "2", "no_recovery_boot")
                if "revert" in keys:
                    check(one("revert")["eligible"] == "1", "ineligible_fallback")
                    row["decision"] = "reverted"
                else:
                    check(reset == "before_confirm", "unexplained_fallback")
                    row["decision"] = "reset_revert"
            if reset == "after_confirm":
                check(len(boots) == 3 and boots[-1]["state"] == "2", "missing_confirmed_reboot")
            if reset != "before_confirm" and not (policy == "P0" and reset == "after_confirm"):
                test = one("diagnostic")
                row["test_us"] = int(test["us"])
                check(test["rc"] == "ESP_OK" and test["loaded"] == "1", "config_failure")
                passed = int(test["count"]) == 20 and row["test_us"] <= record["limit_us"]
                check(passed == bool(int(test["pass"])), "invalid_diagnostic")
                if row["confirmed"]:
                    check((keys.index("diagnostic") < keys.index("confirmed")) == (policy == "P1"),
                          "wrong_confirmation_order")
        if not row["confirmed"]:
            check(row["final_build"] == "A" and row["slot"] == "ota_0", "no_fallback")
        prediction = {"altered": "rejected", "wrong": "rejected", "below": "blocked_floor"}.get(
            fixture, "reset_revert" if reset == "before_confirm" else
            "reverted" if (fixture, policy) == ("silent", "P1") else "confirmed")
        predicted_loss = {"silent": 10, "delayed": 5}.get(row["final_build"], 0)
        check(row["decision"] == prediction and row["loss"] == predicted_loss, "unexpected_outcome")
    except (ValueError, KeyError, IndexError) as e:
        row["error"] = str(e) or "malformed_evidence"
    return row


def span(values):
    return f"{median(values):.1f} ({min(values):.1f}–{max(values):.1f})" if values else "—"


def report(folder):
    meta = json.loads((folder / "environment.json").read_text())
    protocol = ROOT / "protocol.json"
    if sha(protocol) != meta["protocol_sha256"]:
        raise ValueError("Frozen protocol mismatch")
    plan = json.loads(protocol.read_text())
    rows = []
    for line in (folder / "inventory.jsonl").read_text().splitlines():
        rec = json.loads(line)
        log = folder / "logs" / (rec["id"] + ".log")
        if sha(log) != rec["log_sha256"]:
            raise ValueError(f"Log changed: {log}")
        row = evaluate(rec, log, plan)
        row.update(base_commit=meta["base_commit"], source=meta["manifest"]["source"],
                   qemu=meta["qemu"], idf=meta["manifest"]["idf"],
                   image_sha256=meta["manifest"]["sha256"][row["fixture"]],
                   flash_sha256=rec["initial"]["flash.bin"], efuse_sha256=rec["initial"]["efuse.bin"])
        rows.append(row)
    if meta["mode"] == "full":
        for group in ("main", "controls"):
            actual = [[r[k] for k in ("fixture", "trace", "policy", "reset")]
                      for r in rows if r["group"] == group]
            if actual != plan[group]:
                raise ValueError(f"Incomplete or reordered inventory: {group}")
    with (folder / "results.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    main = [r for r in rows if r["group"] == "main"]
    lines = ["# ESP32-C3 confirmation study", "",
             f"{len(main)} main trials · {len(rows)} launches with trial inputs including pilots and controls.",
             f"Flagged rows across all groups = {sum(bool(r['error']) for r in rows)}.", "",
             "Times are host milliseconds from the selection attempt. Values show median (range).",
             "A dash means no correct service window within the single observed window.", "",
             "| Build | Policy | Completed | Confirmed | Reverted | Lost pulses | No correct window | Ready (ms) | Correct (ms) |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for fixture in ("healthy", "silent", "delayed"):
        paired = {}
        for policy in ("P0", "P1"):
            group = [r for r in main if (r["fixture"], r["policy"]) == (fixture, policy)]
            good = [r for r in group if r["error"] in ("", "unexpected_outcome")]
            paired[policy] = {r["trace"]: r for r in good}
            if group:
                cells = [fixture, policy, f"{len(good)}/{len(group)}", sum(r["confirmed"] for r in good),
                         sum(r["decision"] == "reverted" for r in good), sum(r["loss"] for r in good),
                         sum(r["correct_ms"] is None for r in good), span([r["startup_ms"] for r in good]),
                         span([r["correct_ms"] for r in good if r["correct_ms"] is not None])]
                lines.append("| " + " | ".join(map(str, cells)) + " |")
        keys = paired["P0"].keys() & paired["P1"].keys()
        if keys:
            def delta(key):
                return [paired["P1"][t][key] - paired["P0"][t][key] for t in keys]
            lines.append(f"| Paired P1 − P0 | {len(keys)} pairs | | {sum(delta('confirmed'))} | | "
                         f"{sum(delta('loss'))} | | {span(delta('startup_ms'))} | |")
    lines += ["", "## Separate controls", "", "| Run | Fixture | Policy | Reset | Decision | Service |",
              "|---|---|---|---|---|---|"]
    for r in rows:
        if r["group"] == "controls":
            lines.append(f"| [{r['id']}](logs/{r['id']}.log) | {r['fixture']} | {r['policy']} | "
                         f"{r['reset']} | {r['error'] or r['decision']} | {r['final_build']} · {r['observed']} |")
    (folder / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    report(Path(sys.argv[1]))
