"""Read the private SFT files through MLX without loading weights or updating a model."""
from collections import Counter
import json

from hybrid.audit import digest, OUT
from hybrid.build import DEST, GOAL, LIMIT
from hybrid.fetch import LOCK


def read(name):
    return [json.loads(line) for line in (DEST / name).read_text().splitlines()]


def check():
    from experiment_v2.capability import snapshot
    from mlx_lm.tuner.datasets import ChatDataset
    from mlx_lm.utils import load_tokenizer

    meta = json.loads((DEST / "manifest.json").read_text())
    if meta["sources"] != digest(LOCK):
        raise ValueError("Changed source lock")
    for name, expected in meta["files"].items():
        if digest((DEST / name).read_text()) != expected:
            raise ValueError(f"Changed file {name}")
    tok = load_tokenizer(snapshot("7B"))
    owners = {}
    totals = {}
    for split, expected in GOAL.items():
        rows = read(f"sft/{split}.jsonl")
        trace = read(f"trace/{split}.jsonl")
        dataset = ChatDataset(rows, tok, mask_prompt=True)
        if Counter(t["source"] for t in trace) != expected:
            raise ValueError("Wrong mix")
        tokens, targets = Counter(), Counter()
        for row, t in zip(rows, trace, strict=True):
            ids, offset = dataset.process(row)
            if (t["row_hash"] != digest(row) or len(ids) != t["tokens"] or not 0 < offset < len(ids) <= LIMIT
                    or [m["role"] for m in row["messages"]] != ["user", "assistant"]):
                raise ValueError("Invalid message or length " + t["id"])
            if not tok.decode(ids[offset:]).startswith(row["messages"][1]["content"]):
                raise ValueError("Assistant mask misaligned " + t["id"])
            for key in ("family", "entry_point", "commit", "problem_group_id"):
                if key in t and owners.setdefault((key, t[key]), split) != split:
                    raise ValueError("Split leakage")
            tokens[t["source"]] += len(ids)
            targets[t["source"]] += len(ids) - offset
        totals[split] = dict(tokens=tokens, supervised=targets)
    print(json.dumps(totals, indent=2))
    (OUT / "mlx_audit.json").write_text(json.dumps(totals, indent=2)+"\n")


if __name__ == "__main__":
    check()
