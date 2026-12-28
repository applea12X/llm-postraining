"""Phase 10 rules, written before any of its answers or adapters existed.

Phase 9 left two questions that need no new tasks: does the recipe work with other training seeds, and
does a security prompt on the base model do just as well?

Seeds. `a8` and `a9` repeat adapter a7 exactly (data5, configs/phase9-sft-a7.yaml, checkpoints 1000,
1500 and 2000 averaged at 80% strength) with training seeds 1 and 2. Nothing is chosen: both are scored
on every Phase 9 final suite and both are reported, including a run that diverges. The published adapter
stays a7_avg_s8 whatever the outcome.

Prompt control. The base model with the general security system prompt already in gen.py (SYSTEMS["secure"]),
unchanged, on the same suites. It names several safe patterns, so it is a strong control.

These suites were already scored in Phase 9. They measure run-to-run variation, not transfer to unseen
tasks. Sampling settings and seed match Phase 9, so the Phase 9 base and a7 answers are reused.
"""
SEEDS = dict(a7=0, a8=1, a9=2)
STEPS, SCALE = (1000, 1500, 2000), 8
ARMS = ("a7_avg_s8", "base_prompted", "a8_avg_s8", "a9_avg_s8")
# "Replicates" means that a8 and a9 each meet every limit in phase9/design.py. Report each limit either way.
