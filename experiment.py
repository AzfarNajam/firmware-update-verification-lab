"""Run one emulated device at a time. Never reuse trial files across runs."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys

from build_images import IMAGES, ROOT, source_hash
from emulator import launch, pair, provision, sha, stage
from observe import parse, evaluate, report


def command(*args):
    return subprocess.check_output(args, text=True).splitlines()[0]


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def seed_pair(folder, evidence, prefix):
    provision(folder)
    for n in (1, 2):
        log = evidence / f"{prefix}-seed{n}.log"
        result = launch(folder, log, "seeded")
        boots = [v for k, v in parse(log) if k == "boot"]
        if not boots:
            raise RuntimeError(f"No boot event in {log} (status={result['status']})")
        boot = boots[-1]
        if (result["status"] != "ok" or boot["build"] != "A" or boot["state"] != "2"
                or boot["secure"] != "1" or boot["floor"] != "1" or boot["slot"] != "ota_0"
                or (n == 2 and boot["marker"] != "abcdef01")):
            raise RuntimeError(f"Unverified seed, inspect {log}")
    return pair(folder)


def run(directory, mode):
    protocol = ROOT / "protocol.json"
    plan = json.loads(protocol.read_text())
    manifest = json.loads((IMAGES / "manifest.json").read_text())
    if source_hash() != manifest["source"]:
        raise RuntimeError("Rebuild images after changing source")
    for name, digest in manifest["sha256"].items():
        if sha(IMAGES / (name + ".bin")) != digest:
            raise RuntimeError(f"Image changed: {name}")
    meta = dict(manifest=manifest, base_commit=command("git", "rev-parse", "HEAD"),
                qemu=command("qemu-system-riscv32", "--version"), python=sys.version.split()[0],
                system=platform.platform(), protocol_sha256=sha(protocol), mode=mode,
                scripts={s: sha(ROOT / s) for s in ("experiment.py", "emulator.py", "observe.py")})
    directory.mkdir(parents=True)
    logs = directory / "logs"
    logs.mkdir()
    snapshots = ROOT / "artifacts/snapshots" / directory.name
    snapshots.mkdir(parents=True)
    seed = snapshots / "baseline"
    meta["seed"] = seed_pair(seed, logs, "baseline")
    rows = []
    limit = 100000  # conservative pilot only
    pilot = [[b, "fast1", p, "none"] for b in ("healthy", "silent", "delayed")
             for p in ("P0", "P1")]
    if mode != "smoke":
        pilot += plan["controls"]
        meta["floor_seed"] = seed_pair(snapshots / "floor", logs, "floor")
    save(directory / "environment.json", meta)

    def trial(group, index, spec):
        fixture, trace, policy, reset = spec
        code = f"{group}-{index:02}"
        folder = snapshots / code
        origin = snapshots / "floor" if fixture in ("older", "below") else seed
        stage(origin, folder, fixture, policy, reset, plan["traces"][trace], limit)
        log = logs / (code + ".log")
        record = dict(id=code, group=group, fixture=fixture, trace=trace, policy=policy,
                      reset=reset, limit_us=limit, initial=pair(folder))
        try:
            record.update(launch(folder, log))
        except (OSError, subprocess.SubprocessError) as e:
            record.update(status="tool_error", detail=type(e).__name__, events_ms=[])
            log.touch()
        record.update(final=pair(folder), log_sha256=sha(log))
        with (directory / "inventory.jsonl").open("a", encoding="utf8") as f:
            print(json.dumps(record), file=f)
        row = evaluate(record, log, plan)
        print(code, *spec, row["decision"], row["observed"], row["error"], flush=True)
        rows.append(row)
        return row

    for i, spec in enumerate(pilot, 1):
        row = trial("pilot", i, spec)
        if row["error"]:
            raise RuntimeError(f"Pilot failed, inspect {row['id']}")
        if i == 2:
            folder = snapshots / row["id"]
            cold = logs / "confirmed-cold.log"
            if launch(folder, cold)["status"] != "ok" or not any(
                    k == "boot" and v["build"] == "healthy" and v["state"] == "2"
                    and v["slot"] == "ota_1" for k, v in parse(cold)):
                raise RuntimeError("Confirmed B did not survive a fresh launch")
    if mode != "smoke":
        # Lock deadline before the repeat pilot. Round 10x max diagnostic up to ms.
        limit = max(10000, ((max(r["test_us"] or 0 for r in rows) * 10 + 999) // 1000) * 1000)
        meta["deadline_us"] = limit
        save(directory / "environment.json", meta)
        for i, spec in enumerate(pilot, 1):
            row = trial("repeat", i, spec)
            if row["error"] or any(row[k] != rows[i-1][k] for k in ("decision", "observed", "final_build")):
                raise RuntimeError("Pilot not reproducible")
        if mode == "full":
            for group in ("main", "controls"):
                for i, spec in enumerate(plan[group], 1):
                    trial(group, i, spec)
    report(directory)
    if any(r["error"] for r in rows):
        raise SystemExit("Unexpected results retained. See results.csv.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["smoke", "pilot", "full"])
    cli.add_argument("output", type=Path, help="new directory, use a unique name")
    args = cli.parse_args()
    run(args.output, args.mode)
