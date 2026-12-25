"""Average LoRA checkpoints from one training run, optionally at reduced strength.

    python -m phase8.average --run a4 --steps 800 1200 1600 --scale 10 --out adapters/phase8/a4_avg
"""
import argparse
import json
from pathlib import Path

import mlx.core as mx

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--steps", type=int, nargs="+", required=True)
    ap.add_argument("--scale", type=float, required=True, help="LoRA scale; training used 10")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    src = Path("adapters/phase8")/a.run
    parts = [mx.load(str(src/f"{s:07d}_adapters.safetensors")) for s in a.steps]
    if any(p.keys() != parts[0].keys() for p in parts):
        raise SystemExit("Checkpoints hold different weights")
    a.out.mkdir(parents=True)
    mx.save_safetensors(str(a.out/"adapters.safetensors"), {k: sum(p[k] for p in parts)/len(parts) for k in parts[0]})
    cfg = json.loads((src/"adapter_config.json").read_text())
    cfg["lora_parameters"]["scale"] = a.scale
    cfg["averaged_steps"] = a.steps
    (a.out/"adapter_config.json").write_text(json.dumps(cfg, indent=4)+"\n")
