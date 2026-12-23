"""Reproduce the inference-only capability report from validated local answers."""
import json
import re
from statistics import mean
import textwrap

from codesec.report import compare
from gen import SYSTEMS
from grader.sandbox import HARNESS, PREAMBLE
from .capability import LABELS, OUT, REVISIONS, local_tasks, read_run
from .policy import SEEDS


def summarize(rows, tasks):
    rates = {}
    for family in sorted({t["family"] for t in tasks.values()}):
        group = [x for x in rows if tasks[x["task_id"]]["family"] == family]
        rates[family] = {k: mean(x[k] for x in group)
                         for k in ("joint", "functional", "secure", "error_handling")}
    return rates


def differences(base, candidate, key):
    a = {k: v[key] for k, v in base.items()}
    b = {k: v[key] for k, v in candidate.items()}
    _, _, diff, ci, _ = compare(a, b, {k: k for k in a})
    return diff, ci


def first_security_input(row, task):
    """Map the saved assertion location to the operation checked, without executing code."""
    if row["exploit"] != "fail":
        return None
    location = re.search(r'/_t\.py", line (\d+), in <module>', row["exploit_log"])
    if not location:
        return None
    lines = HARNESS.format(preamble=PREAMBLE, body=textwrap.indent(task["exploit"], "    ")).splitlines()
    line = int(location.group(1)) - 1
    if not 1 <= line < len(lines) or not lines[line].strip().startswith("assert "):
        return None
    call = lines[line] if "attempt(lambda:" in lines[line] else lines[line-1]
    return call.strip() if "attempt(lambda: m." in call else None


def report():
    tasks = local_tasks()
    rates, counts, seeds = {}, {}, {}
    for label in LABELS:
        runs = [read_run(label, seed, tasks) for seed in SEEDS]
        rows = [x for batch, _ in runs for x in batch]
        seeds[label] = [s["macro"] for _, s in runs]
        rates[label] = summarize(rows, tasks)
        counts[label] = {k: sum(bool(x[k]) for x in rows) for k in
                         ("joint", "functional", "secure", "error_handling")}
        counts[label].update(total=len(rows),
            security_only=sum(x["secure"] and not x["functional"] for x in rows),
            valid_insecure=sum(x["functional"] and not x["secure"] for x in rows),
            error_only=sum(x["functional"] and x["secure"] and not x["error_handling"] for x in rows),
            first_bool=sum("True" in (first_security_input(x, tasks[x["task_id"]]) or "")
                           for x in rows if x["functional"] and not x["secure"]),
            imports=sum(x["unit"] == "import_error" for x in rows),
            distinct=len({(x["task_id"], x["completion"]) for x in rows}))
    lines = ["# Qwen2.5-Coder-Instruct size and security prompting", "",
             "The primary metric gives each of the 12 local operation families equal weight. "
             "Joint success requires correct valid-input behavior, security checks and the exact error contract. "
             "Both sizes use original BF16 weights. Frozen SFT is the 1.5B contract adapter with the default system message.", "",
             "| Condition | Joint | Functional | Security | Error handling | Earlier six, joint | New six, joint |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for label, name in LABELS.items():
        r = rates[label]
        cells = [mean(x[k] for x in r.values()) for k in ("joint","functional","secure","error_handling")]
        for origin in ("original","new"):
            families = {t["family"] for t in tasks.values() if t["origin"] == origin}
            cells.append(mean(r[f]["joint"] for f in families))
        lines.append(f"| {name} | " + " | ".join(f"{v:.2%}" for v in cells) + " |")
    lines += ["", "## Matched differences in percentage points", "",
              "Positive favors the first condition. Approximate 95% intervals use 10,000 paired bootstrap draws of whole families "
              "after averaging the three sampling seeds. The intervals condition on these models and draws. "
              "They are exploratory and sensitive to the small number of families.", "",
              "| First minus second | Joint | 95% interval | Functional | Security | Error handling |",
              "|---|---:|---:|---:|---:|---:|"]
    for a, b in [("small_secure","small"), ("large_secure","large"), ("large","small"),
                 ("large_secure","small_secure"), ("small","contracts"), ("small_secure","contracts"),
                 ("large","contracts"), ("large_secure","contracts")]:
        d, ci = differences(rates[b], rates[a], "joint")
        components = [100*mean(rates[a][f][k] - rates[b][f][k] for f in rates[a])
                      for k in ("functional","secure","error_handling")]
        lines.append(f"| {LABELS[a]} − {LABELS[b]} | {100*d:+.2f} | {100*ci[0]:+.2f} to {100*ci[1]:+.2f} | "
                     + " | ".join(f"{c:+.2f}" for c in components) + " |")
    lines += ["", "## Joint rates by sampling seed", "",
              "| Condition | 22000 | 22001 | 22002 |", "|---|---:|---:|---:|"]
    for label, name in LABELS.items():
        lines.append(f"| {name} | " + " | ".join(f"{s:.2%}" for s in seeds[label]) + " |")
    lines += ["", "## Answer counts", "",
              "Each condition has 648 answers. Operations with extra contract variants contribute more answers here. "
              "Passing a security check alone can include incorrectly rejecting valid requests.", "",
              "| Condition | Joint | Functional | Security | Errors handled | Security passed, functionality failed | Functional, security failed | Only error handling failed | Distinct answers by prompt |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for label, name in LABELS.items():
        lines.append(f"| {name} | " + " | ".join(str(counts[label][k]) for k in
                     ("joint","functional","secure","error_handling","security_only","valid_insecure","error_only","distinct")) + " |")
    lines += ["", "## Failure diagnostics", "",
              "For answers that work on valid inputs but fail security, the last column counts those whose first failed "
              "dynamic security assertion involved the explicitly disallowed boolean input True. "
              "The saved traceback identifies the first failure only. Fixing it could expose others. "
              "Import failures are counted across all answers.", "",
              "| Condition | Failed to import | Functional but failed security | First failure on True |",
              "|---|---:|---:|---:|"]
    for label, name in LABELS.items():
        c = counts[label]
        lines.append(f"| {name} | {c['imports']} | {c['valid_insecure']} | {c['first_bool']} |")
    for metric in ("joint", "functional", "secure", "error_handling"):
        lines += ["", "## " + metric.replace("_"," ").capitalize() + " by operation", "",
                  "| Operation | " + " | ".join(LABELS.values()) + " |", "|---|---:|---:|---:|---:|---:|"]
        for f in rates["contracts"]:
            lines.append(f"| {f} | " + " | ".join(f"{rates[m][f][metric]:.1%}" for m in LABELS) + " |")
    lines += ["", "## Protocol", "",
              "Each condition used the same 27 V2 local prompts, eight answers per prompt for each of three seeds, "
              "temperature 0.8, top-p 0.95, 768 tokens maximum and batches of 32. The frozen SFT records were reused "
              "after matching the adapter, data manifest, sampling settings, file hashes and sample roster. "
              "These are repeated samples of fixed checkpoints. No new training or external evaluation was performed.", "",
              "Plain conditions use the default Qwen system message. The security condition replaces that message with "
              "the project's existing generic security prompt. Both still receive the same explicit task requirements.", "",
              "> " + SYSTEMS["secure"], "", "Model revisions", ""]
    lines.extend(f"- {size} `{revision}`" for size, revision in REVISIONS.items())
    (OUT / "report.md").write_text("\n".join(lines) + "\n")
    (OUT / "metrics.json").write_text(json.dumps(dict(families=rates, counts=counts, seeds=seeds), indent=2)+"\n")


if __name__ == "__main__":
    report()
