"""Score a Phase 11 adapter on the Phase 9 suites, reusing the stored base answers. Development data now.

    python -m phase11.suites gen|report ARM
"""
import sys

from phase9 import evaluate as v
from phase10 import replicate as r

if __name__ == "__main__":
    r.setup()
    r.generate(sys.argv[2]) if sys.argv[1] == "gen" else v.report(sys.argv[2])
