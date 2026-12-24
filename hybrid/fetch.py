"""Fetch only pinned training files and upstream documentation."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
import json
from pathlib import Path
import subprocess

ROOT = Path("external/hybrid")
LOCK = json.loads(Path(__file__).with_name("sources.json").read_text())


def valid(path, size, expected):
    if not path.is_file() or path.stat().st_size != size:
        return False
    h = sha256() if len(expected) == 64 else sha1(f"blob {size}\0".encode())
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest() == expected


def fetch(job, download=True):
    name, file = job
    info = LOCK[name]
    target = ROOT / name / file
    if valid(target, *info["files"][file]):
        return
    if not download or target.exists():
        raise ValueError(f"Missing or changed source {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    url = ("https://raw.githubusercontent.com/{repo}/{revision}/" if name == "safe" else
           "https://huggingface.co/datasets/{repo}/resolve/{revision}/").format(**info) + file
    tmp = target.with_suffix(target.suffix + ".partial")
    subprocess.run(["curl", "--proto", "=https", "-fsSL", "--retry", "3", "--max-time", "900",
                    "-o", str(tmp), url], check=True)
    if not valid(tmp, *info["files"][file]):
        raise ValueError(f"Bad download {file}")
    tmp.replace(target)
    print("Verified", target, flush=True)


def verify(download=False):
    jobs = [(name, f) for name in ("safe", "clean", "parent") for f in LOCK[name]["files"]]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda j: fetch(j, download), jobs))


if __name__ == "__main__":
    verify(download=True)
