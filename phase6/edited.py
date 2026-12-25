"""Optional offline inference for revised prompts, using only the two frozen models."""
from hashlib import sha256
import json
import os
from pathlib import Path

from phase5.plan import SEEDS
from .replay import ROOT, TRACE, saved, stamp
from .requirements import CHECKS, prompts

OUT = TRACE.parent / "edits"
ADAPTER = Path("adapters/phase5/hybrid")
ARMS = ("base", "hybrid")
DRAWS = 4
NAMES = sorted(CHECKS)


def spec(arm, seed):
    protocol = json.loads((ROOT / "protocol.json").read_text())
    weights = json.loads((ROOT / "hybrid.json").read_text())["weights"] if arm == "hybrid" else None
    return dict(arm=arm, seed=seed, revision=protocol["base"], adapter=weights, protocol=stamp(protocol),
                prompts=stamp(dict(prompts())), draws=DRAWS, generation=protocol["generation"])


def read(arm, seed):
    batch = json.loads((OUT / f"{arm}_{seed}.json").read_text())
    rows = batch["rows"]
    if (batch["spec"] != spec(arm, seed) or batch["digest"] != stamp(rows)
            or [(r["name"], r["sample_idx"]) for r in rows] !=
            [(n, i) for n in NAMES for i in range(DRAWS)]):
        raise ValueError("Edited batch mismatch")
    return rows


def generate(arm):
    if os.getenv("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("Use HF_HUB_OFFLINE=1")
    from experiment_v2.capability import snapshot
    from mlx_utils import chat_ids, generate_many, load_model

    list(saved(CHECKS))
    base = snapshot("7B")
    if base.name != spec(arm, SEEDS[0])["revision"]:
        raise ValueError("Wrong base")
    if arm == "hybrid":
        receipt = json.loads((ROOT / "hybrid.json").read_text())
        for filename, key in [("adapters.safetensors", "weights"), ("adapter_config.json", "config")]:
            if sha256((ADAPTER / filename).read_bytes()).hexdigest() != receipt[key]:
                raise ValueError("Wrong adapter")
    model = None
    OUT.mkdir(parents=True, exist_ok=True)
    for seed in SEEDS:
        path = OUT / f"{arm}_{seed}.json"
        if not path.exists():
            if model is None:
                model, tok = load_model(str(base), str(ADAPTER) if arm == "hybrid" else None)
                model.eval()
            settings = spec(arm, seed)
            g = settings["generation"]
            items = [(n, i) for n in NAMES for i in range(DRAWS)]
            encoded = {n: chat_ids(tok, prompt) for n, prompt in prompts()}
            print("Edited prompts", arm, seed, flush=True)
            answers = generate_many(model, tok, [encoded[n] for n, _ in items],
                                    max_tokens=g["max_tokens"], temp=g["temp"], top_p=g["top_p"],
                                    seed=seed, batch_size=g["batch"])
            rows = [dict(name=n, sample_idx=i, completion=text)
                    for (n, i), text in zip(items, answers, strict=True)]
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(spec=settings, digest=stamp(rows), rows=rows)))
            tmp.replace(path)
        print(arm, seed, len(read(arm, seed)), "saved", flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=ARMS)
    generate(parser.parse_args().arm)
