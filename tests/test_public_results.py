from pathlib import Path
import shutil
from xml.etree import ElementTree

import pytest

from scripts import results
from scripts.check_public import broken_links


def test_published_estimates_and_figures():
    rates = results.aggregate()
    assert rates["contracts"]["passes"] == 290
    assert rates["contracts"]["joint"] == pytest.approx(0.4212962963)
    assert rates["large_secure"]["extra"] == 267
    assert rates["dpo"]["steps"] == "10, 0, 0"
    assert rates["dpo"]["passes"] - rates["sft"]["passes"] == 1
    for diagnostic in (True, False):
        assert ElementTree.fromstring(results.chart(rates, diagnostic)).tag.endswith("svg")
    results.render(check=True)


@pytest.mark.parametrize("case", ["duplicate", "missing", "impossible", "fallback", "diagnostic"])
def test_incomplete_or_inconsistent_counts(tmp_path, case):
    for name in ("families.csv", "sensitivity.csv"):
        shutil.copy(results.OUT / name, tmp_path)
    path = tmp_path / ("sensitivity.csv" if case == "diagnostic" else "families.csv")
    lines = path.read_text().splitlines()
    if case in ("missing", "diagnostic"):
        lines.pop()
    elif case == "duplicate":
        lines.append(lines[1])
    elif case == "impossible":
        lines[1] = lines[1].rsplit(",", 1)[0] + ",17"
    else:
        i = next(i for i, line in enumerate(lines) if line.startswith("grpo,0,0,coldest_sample,"))
        lines[i] = "grpo,0,0,coldest_sample,16,0,0,0,0"
    path.write_text("\n".join(lines))
    with pytest.raises(ValueError):
        results.aggregate(tmp_path)


def test_visible_links_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("doc.md").write_text("[local](results/log.md) [test](tests) [web](https://example.org)")
    assert list(broken_links({"doc.md", "tests/test.py"})) == ["doc.md links to unavailable results/log.md"]
