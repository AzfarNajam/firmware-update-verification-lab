"""Deterministic trace gaps in microseconds and paired order. No outcome data."""
import json
from pathlib import Path
import random


def protocol():
    rng = random.Random(195268)
    traces = {}
    for kind, count in (("slow", 3), ("fast", 3), ("burst", 4)):
        for i in range(count):
            if kind == "slow":
                gaps = [rng.randint(1800, 3300) for _ in range(100)]
            elif kind == "fast":
                gaps = [rng.randint(40, 160) for _ in range(100)]
            else:
                gaps = [rng.randint(4000, 9500) if j % (5+i) == 0 else rng.randint(10, 70)
                        for j in range(100)]
            traces[f"{kind}{i+1}"] = gaps
    pairs = [(b, t) for b in ("healthy", "silent", "delayed") for t in traces]
    rng.shuffle(pairs)
    order = [[b, t, p, "none"] for b, t in pairs for p in rng.sample(["P0", "P1"], 2)]
    controls = [["healthy", "fast1", p, r] for r in ("after_select", "before_confirm", "after_confirm")
                for p in ("P0", "P1")]
    controls += [[b, "fast1", "P1", "none"] for b in ("altered", "wrong", "below", "older")]
    return dict(traces=traces, main=order, controls=controls)


if __name__ == "__main__":
    Path("protocol.json").write_text(json.dumps(protocol(), indent=2) + "\n", newline="\n")
