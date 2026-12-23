"""Run each V2 arm in a new process and verify it before moving on."""
import subprocess
import sys
import time

from . import data
from .compare import verify_arm
from .policy import METHODS, SEEDS


def run():
    tasks, _, _, _ = data.load()
    for seed in SEEDS:
        for method in METHODS:
            start = time.monotonic()
            folder = data.ADAPTERS / method / str(seed)
            if not (folder / "training.json").exists():
                print(time.ctime(), "starting", method, seed, flush=True)
                subprocess.run([sys.executable, "-u", "-m", "experiment_v2.train",
                                method, "--seed", str(seed)], check=True)
            _, record = verify_arm(method, seed, tasks)
            print(time.ctime(), "verified", method, seed, "step", record["kept_step"],
                  "elapsed seconds", round(time.monotonic() - start), flush=True)
    subprocess.run([sys.executable, "-u", "-m", "experiment_v2.compare"], check=True)
    print(time.ctime(), "V2 comparison complete", flush=True)


if __name__ == "__main__":
    run()
