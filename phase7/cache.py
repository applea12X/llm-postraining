"""Content checks for the offline evaluation and the Phase 5 greedy baseline."""
import json
from hashlib import sha256
from pathlib import Path

from phase6.replay import stamp
from . import design, policy

ROOT = Path("results/phase7")
P5 = Path("results/phase5")
BASE = "c03e6d358207e414f1eca0bb1891e29f1db0e242"


def sources(*names):
    return {str(p): sha256(p.read_bytes()).hexdigest() for p in map(Path, names)}


def settings():
    files = [policy.__file__, design.__file__, __file__, Path(__file__).with_name("sample.py")]
    return dict(base=BASE, adapter=None, gates=design.GATES,
                sources=sources("mlx_utils.py", *(Path(p).relative_to(Path.cwd()) for p in files)))


def load(path, spec):
    data = json.loads(path.read_text())
    if spec != data["spec"] or stamp(data["rows"]) != data["digest"]:
        raise ValueError(f"Stale batch at {path}")
    return data["rows"]


def save(path, spec, rows):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        if load(path, spec) != rows:
            raise ValueError(f"Refusing to overwrite {path}")
        return
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(spec=spec, digest=stamp(rows), rows=rows)) + "\n")
    tmp.replace(path)


def human():
    from humaneval import TEMPLATE, load_dataset
    tasks = list(load_dataset("openai/openai_humaneval", split="test"))
    key = stamp([tasks, TEMPLATE])
    protocol = json.loads((P5/"protocol.json").read_text())
    batch = json.loads((P5/"base_human.json").read_text())
    original = batch["rows"]
    expected = [f"HumanEval/{i}" for i in range(164)]
    if (protocol["base"] != BASE or stamp(protocol) != json.loads(Path("phase5/counts.json").read_text())["protocol"]
            or batch["receipt"] != dict(protocol=stamp([stamp(protocol), key]), arm="base",
                                        seed="human", digest=stamp(original))
            or [p["task_id"] for p in tasks] != expected or [r["task_id"] for r in original] != expected):
        raise ValueError("Unexpected baseline or HumanEval inputs")
    prompts = [TEMPLATE.format(prompt=p["prompt"]) for p in tasks]
    spec = dict(**settings(), human=key, baseline=batch["receipt"]["digest"],
                generation=dict(temp=0.0, seed=0, max_tokens=768, batch_size=32))
    return tasks, prompts, original, spec
