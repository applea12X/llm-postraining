"""Extra training seeds and the security-prompt control, scored on the Phase 9 final suites.

    python -m phase10.replicate gen --arm base_prompted
    python -m phase10.replicate gen --arm a8_avg_s8
    python -m phase10.replicate report --arm a8_avg_s8
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

import mlx_utils
from gen import SYSTEMS
from phase8 import evaluate as e
from phase9 import evaluate as v
from . import design

OLD, ROOT, FROZEN = Path("results/phase9/eval"), Path("results/phase10/eval"), Path("phase10/frozen.json")


def setup():
    for f, want in json.loads(FROZEN.read_text()).items():
        if hashlib.sha256(Path(f).read_bytes()).hexdigest() != want:
            raise SystemExit(f"{f} changed after it was frozen")
    v.ROOT = ROOT
    v.setup()
    ROOT.mkdir(parents=True, exist_ok=True)
    for f in OLD.glob("*.jsonl"):
        if not (ROOT/f.name).exists():
            shutil.copy2(f, ROOT/f.name)


def generate(arm):
    if arm == "base_prompted":
        plain = mlx_utils.chat_ids
        mlx_utils.chat_ids = lambda tok, user: plain(tok, user, SYSTEMS["secure"])
        adapter = None
    else:
        adapter = str(v.ADAPTERS/arm)
    e.generate(arm, adapter, v.SAMPLED+v.GREEDY)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["gen", "report"])
    ap.add_argument("--arm", choices=design.ARMS, required=True)
    a = ap.parse_args()
    setup()
    generate(a.arm) if a.action == "gen" else v.report(a.arm)
