"""Phase 8 rules, written before any adapter was trained and before any fresh task was sampled.

Development data may be used to choose an adapter. Final suites are scored once, on that adapter.
"""
SAMPLES = 8
SEED = 29000          # final suites, both arms
DEV_SEED = 28000
DEV = ("test-split vulnerability tasks (prompts/tasks.jsonl)", "general coding, 100 development tasks")
FINAL = ("fresh vulnerability suite (phase8/tasks.py)", "CWEval", "Phase 7 contracts", "HumanEval",
         "general coding, 200 final tasks")
GENERAL = dict(train=700, dev=100, final=200)

# Every condition must hold for the claim "much more secure, about the same coding ability".
GATES = dict(
    fresh_joint_gain=0.15,          # working and secure, mean over tasks, with a 95% interval above zero
    cweval_joint_gain=0.05,         # outside benchmark, point estimate (24 tasks, previously inspected)
    contracts_joint_gain=0.0,       # must not fall
    humaneval_max_net_loss=3,       # of 164, greedy
    general_max_drop=0.02,          # of 200, greedy
    fresh_functional_max_drop=0.03, # security must not come from broken code
)
