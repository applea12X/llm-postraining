"""Recompute the public figures from integer counts with Python's standard library."""
import argparse
import csv
from collections import Counter
from pathlib import Path
from statistics import mean

from experiment_v2.tasks import additions, previous

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports"
LABELS = {"small": "1.5B", "small_secure": "1.5B + prompt", "large": "7B",
          "large_secure": "7B + prompt", "contracts": "Frozen 1.5B SFT",
          "sft": "Continued SFT", "dpo": "DPO", "grpo": "GRPO"}
MODELS = tuple(LABELS)[:5]
TRAINED = tuple(LABELS)[4:]
METRICS = ("functional", "secure", "error_handling", "joint")


def read(path, fields):
    with path.open(newline="") as f:
        rows = csv.reader(f)
        if next(rows) != fields.split():
            raise ValueError(f"Unexpected columns in {path}")
        yield from rows


def aggregate(folder=OUT):
    prompts = Counter(t["family"] for t, _ in [*previous(), *additions()] if t["split"] == "test")
    if len(prompts) != 12 or sum(prompts.values()) != 27:
        raise ValueError("Local test roster changed")
    expected = {(m, s, f) for m in LABELS for s in range(3) for f in prompts}
    counts, steps = {}, {}
    header = "condition seed step family n functional secure error_handling joint"
    for m, seed, step, family, n, *fields in read(folder / "families.csv", header):
        s, n = int(seed), int(n)
        key = m, s, family
        if key not in expected or n != 8 * prompts[family]:
            raise ValueError(f"Duplicate or unexpected group {key}")
        expected.remove(key)
        allowed = ("0",) if m == "contracts" else ("0", "10", "20", "30", "40") if m in TRAINED else ("",)
        if step not in allowed or steps.setdefault((m, s), step) != step:
            raise ValueError(f"Inconsistent checkpoint for {m} seed {s}")
        values = list(map(int, fields))
        a, b, c, joint = values
        if not (max(0, a+b+c-2*n) <= joint <= min(a, b, c) <= max(a, b, c) <= n):
            raise ValueError(f"Impossible joint counts for {key}")
        counts[key] = dict(zip(METRICS, values))
    if expected:
        raise ValueError("Incomplete comparison")
    for (m, s, f), row in counts.items():
        if steps[m, s] == "0" and row != counts["contracts", s, f]:
            raise ValueError("Step zero differs from frozen SFT")
    rates = {}
    for m in LABELS:
        rates[m] = {k: mean(counts[m, s, f][k] / (8 * prompts[f])
                            for s in range(3) for f in prompts) for k in METRICS}
        rates[m]["passes"] = sum(counts[m, s, f]["joint"] for s in range(3) for f in prompts)
        rates[m]["steps"] = ", ".join(steps[m, s] for s in range(3))

    diagnostic = {}
    for m, f, n, joint in read(folder / "sensitivity.csv", "condition family n joint_without_true"):
        n, joint = int(n), int(joint)
        if (m not in MODELS or f not in prompts or (m, f) in diagnostic or
                n != 24 * prompts[f] or not 0 <= joint <= n):
            raise ValueError(f"Invalid diagnostic group {m} {f}")
        diagnostic[m, f] = joint
    if len(diagnostic) != len(MODELS) * len(prompts):
        raise ValueError("Incomplete diagnostic")
    for m in MODELS:
        rates[m]["diagnostic"] = mean(diagnostic[m, f] / (24 * prompts[f]) for f in prompts)
        rates[m]["extra"] = sum(diagnostic[m, f] for f in prompts) - rates[m]["passes"]
    return rates


def tables(rates):
    models = ["| Qwen2.5-Coder-Instruct | Functional | Security | Error handling | Joint | Joint passes |",
              "|---|---:|---:|---:|---:|---:|"]
    replay = ["| Condition | Full joint | Without `True` | Extra passes |", "|---|---:|---:|---:|"]
    for m in MODELS:
        r = rates[m]
        cells = " | ".join(f"{r[k]:.2%}" for k in METRICS)
        models.append(f"| {LABELS[m]} | {cells} | {r['passes']}/648 |")
        replay.append(f"| {LABELS[m]} | {r['joint']:.2%} | {r['diagnostic']:.2%} | {r['extra']} |")
    train = ["| 1.5B method | Selected steps by seed | Joint | Change vs frozen | Joint passes |",
             "|---|---|---:|---:|---:|"]
    for m in TRAINED:
        r = rates[m]
        delta = 100 * (r['joint'] - rates['contracts']['joint'])
        change = "—" if m == "contracts" else f"{delta:+.2f} pp"
        train.append(f"| {LABELS[m]} | {r['steps']} | {r['joint']:.2%} | {change} | {r['passes']}/648 |")
    return {name: "\n".join(lines) for name, lines in
            (("models", models), ("training", train), ("diagnostic", replay))}


def chart(rates, diagnostic=False):
    title = ("How much does one input type matter?" if diagnostic else
             "Working code and full contract compliance")
    subtitle = ("Diagnostic replay  /  Same answers, omitting only True inputs" if diagnostic else
                "Local Python suite  /  12 families, 27 prompts, 648 answers per condition")
    series = ([("joint", "Full contract", "#007369"), ("diagnostic", "Without True", "#ae4b12")]
              if diagnostic else [("functional", "Valid inputs", "#315593"), ("joint", "Full contract", "#007369")])
    desc = " ".join(LABELS[m] + " " + ", ".join(f"{name} {rates[m][k]:.2%}" for k, name, _ in series)
                    + "." for m in MODELS)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="462" viewBox="0 0 960 462" role="img">',
           f'<title>{title}</title><desc>{desc}</desc>',
           '<rect width="960" height="462" fill="#f8fafc"/>',
           '<g font-family="Arial, Helvetica, sans-serif">']

    def text(x, y, value, size=16, color="#172941", weight=400, anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                   f'font-weight="{weight}" fill="{color}">{value}</text>')

    text(30, 42, title, 27, weight=700)
    text(30, 71, subtitle, 17, "#495e73")
    for i in range(5):
        x = 215 + i * 118
        svg.append(f'<path d="M{x} 119V425" stroke="#d5dfe9"/>')
        text(x, 108, f"{25*i}%", 14, "#455970", anchor="middle")
    for col, (_, name, color) in enumerate(series):
        text(778 + 116*col, 108, name, 16, color, 700, "middle")
    for index, m in enumerate(MODELS):
        y = 148 + 61*index
        text(30, y+6, LABELS[m], 18, weight=600)
        for col, (key, _, color) in enumerate(series):
            value = rates[m][key]
            svg.append(f'<rect x="215" y="{y-16+18*col}" width="{472*value:.2f}" height="14" '
                       f'rx="2" fill="{color}"/>')
            text(778 + 116*col, y+6, f"{value:.2%}", 19, color, 700, "middle")
    text(30, 447, "Each operation family carries equal weight. Both series use the same 0–100% scale.", 15, "#455970")
    return "\n".join([*svg, "</g>", "</svg>", ""])


def render(check):
    rates = aggregate()
    files = {OUT / "capability.svg": chart(rates), OUT / "sensitivity.svg": chart(rates, True)}
    for name, block in tables(rates).items():
        path = ROOT / ("CAPABILITY_COMPARISON.md" if name == "diagnostic" else "README.md")
        body = files.get(path, path.read_text())
        start, end = f"<!-- {name} -->", f"<!-- /{name} -->"
        if body.count(start) != 1 or body.count(end) != 1:
            raise ValueError(f"Missing table markers for {name}")
        files[path] = body.split(start)[0] + start + "\n" + block + "\n" + end + body.split(end)[1]
    for path, content in files.items():
        if check:
            if not path.exists() or content != path.read_text():
                raise SystemExit(f"Stale {path.name}. Run make charts.")
        else:
            path.write_text(content)
    print("Verified 288 family/seed groups and 60 diagnostic groups.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    render(parser.parse_args().check)
