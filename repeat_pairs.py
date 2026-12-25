"""Repeat incomplete main pairs on new copies of the untouched starting snapshot."""
import json
from pathlib import Path
import sys
from build_images import ROOT, IMAGES
from emulator import launch, pair, sha, stage
from observe import evaluate

def repeat(study, output):
    meta = json.loads((study / "environment.json").read_text())
    plan = json.loads((ROOT / "protocol.json").read_text())
    inventory = [json.loads(line) for line in (study / "inventory.jsonl").read_text().splitlines()]
    main = [r for r in inventory if r["group"] == "main"]
    incomplete = {(r["fixture"], r["trace"]) for r in main if r["status"] != "ok"}
    seed = ROOT / "artifacts/snapshots" / study.name / "baseline"
    if pair(seed) != meta["seed"] or sha(ROOT / "protocol.json") != meta["protocol_sha256"]:
        raise ValueError("Starting state changed")
    output.mkdir(parents=True)
    for rec in main:
        fixture, trace = rec["fixture"], rec["trace"]
        if (fixture, trace) not in incomplete:
            continue
        run_id = rec["id"]
        folder = ROOT / "artifacts/snapshots" / output.name / run_id
        log = output / (run_id + ".log")
        if sha(IMAGES / (fixture + ".bin")) != meta["manifest"]["sha256"][fixture]:
            raise ValueError("Fixture changed")
        stage(seed, folder, fixture, rec["policy"], rec["reset"], plan["traces"][trace], rec["limit_us"])
        if pair(folder) != rec["initial"]:
            raise ValueError("Starting pair changed")
        result = {k: rec[k] for k in ("id", "fixture", "trace", "policy", "initial", "reset", "limit_us")}
        result.update(group="supplement", **launch(folder, log))
        result.update(final=pair(folder), log_sha256=sha(log))
        row = evaluate(result, log, plan)
        print(run_id, fixture, trace, rec["policy"], row["decision"], row["observed"], row["error"])
        with (output / "inventory.jsonl").open("a") as out:
            print(json.dumps(result), file=out)

if __name__ == "__main__":
    repeat(Path(sys.argv[1]), Path(sys.argv[2]))
