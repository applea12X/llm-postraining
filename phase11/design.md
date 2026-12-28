# Phase 11 rules, written before any Phase 11 adapter was trained

- **Question.** Does training on a wider range of weakness types make the outside gain larger, and does it reach types outside the training tasks?
- **Why.** On SeCodePLT the published adapter gained 5.9 points overall and nothing on types its training had not covered.
- **Training material.** The published adapter's training set plus 78 original tasks in 14 more groups (`phase11/train_tasks.py`), answered by the base model itself. The groups were chosen after reading the SeCodePLT per-type results.
- **Development data.** SeCodePLT (`phase10/outside.py`) and the Phase 9 suites. Results on them are development results, because this recipe was designed after seeing them.
- **Transfer.** `phase11/held.py` has three types that no training task covers: spreadsheet formulas, directory filters and planted links. It has only 8 tasks, so it can show a large effect and no more. It was locked before the training tasks were written.
- **Candidate b1.** Seed 0, the a7 settings, checkpoints averaged and scaled as before. Learning-rate schedule and steps are stretched to the larger set.
- **Adopt the recipe over a7 only if** SeCodePLT works-and-secure rises above a7's 42.8%, working answers are within 3 points of the base model on SeCodePLT, and the Phase 9 limits still hold.
- **Repeat.** An adopted recipe is trained with two more seeds, and all three results are reported.
- **Clean test.** A gain is claimed from a benchmark that no recipe decision has used. None is chosen yet. The 83 reserved CodeSecEval tasks stay closed under `PHASE1_EVAL_PLAN.md` unless the project owner changes that rule.
