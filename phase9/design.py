"""Phase 9 rules, written before its held-out tasks were sampled and before any Phase 9 training.

The Phase 8 limits stay as they were. Two are added: working answers on CWEval, which Phase 8 lost,
and the security gain on held-out typed stubs. Development data may choose the adapter. The final
suites are scored once, on that adapter. CWEval, contracts, HumanEval and ordinary coding were
already seen in Phase 8, so only the new held-out tasks are untouched evidence.
"""
SAMPLES = 8
SEED = 31000
FINAL = ("held-out security tasks (phase9/tasks.py)", "CWEval", "Phase 7 contracts", "HumanEval",
         "ordinary coding, 198 final tasks")
GATES = dict(
    fresh_joint_gain=0.15,            # working and secure, 95% interval above zero
    fresh_functional_max_drop=0.03,
    fresh_stub_joint_gain=0.0,        # typed-stub half alone must rise (strictly above zero)
    cweval_joint_gain=0.05,
    cweval_functional_max_drop=0.03,  # new
    contracts_joint_gain=0.0,
    humaneval_max_net_loss=3,
    general_max_drop=0.02,            # scored with example code removed from both models' answers
)
