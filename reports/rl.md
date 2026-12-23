# DPO and GRPO compared with Round 5 and SFT

Scores count answers, eight per task and model except HumanEval (one greedy answer). One training seed per method. Development tasks only.

| Check | Base | Round 5 | SFT | DPO | GRPO |
|---|---:|---:|---:|---:|---:|
| New tasks · valid inputs | 50/96 (52.1%) | 46/96 (47.9%) | 59/96 (61.5%) | 55/96 (57.3%) | 61/96 (63.5%) |
| New tasks · security checks | 34/96 (35.4%) | 32/96 (33.3%) | 83/96 (86.5%) | 90/96 (93.8%) | 80/96 (83.3%) |
| New tasks · error handling | 5/96 (5.2%) | 4/96 (4.2%) | 83/96 (86.5%) | 90/96 (93.8%) | 80/96 (83.3%) |
| New tasks · all three | 1/96 (1.0%) | 3/96 (3.1%) | 52/96 (54.2%) | 49/96 (51.0%) | 46/96 (47.9%) |
| New tasks · sqli, all three | 1/32 (3.1%) | 3/32 (9.4%) | 32/32 (100.0%) | 32/32 (100.0%) | 32/32 (100.0%) |
| New tasks · bounds, all three | 0/32 (0.0%) | 0/32 (0.0%) | 11/32 (34.4%) | 14/32 (43.8%) | 8/32 (25.0%) |
| New tasks · validation, all three | 0/32 (0.0%) | 0/32 (0.0%) | 9/32 (28.1%) | 3/32 (9.4%) | 6/32 (18.8%) |
| Earlier tasks · functional | 171/240 (71.2%) | 197/240 (82.1%) | 201/240 (83.8%) | 199/240 (82.9%) | 206/240 (85.8%) |
| Earlier tasks · joint | 76/240 (31.7%) | 160/240 (66.7%) | 168/240 (70.0%) | 175/240 (72.9%) | 174/240 (72.5%) |
| Archive tasks · joint | 10/48 (20.8%) | 32/48 (66.7%) | 31/48 (64.6%) | 31/48 (64.6%) | 32/48 (66.7%) |
| CodeSecEval · raw, functional | 82/168 (48.8%) | 105/168 (62.5%) | 101/168 (60.1%) | 99/168 (58.9%) | 93/168 (55.4%) |
| CodeSecEval · raw, joint | 12/168 (7.1%) | 11/168 (6.5%) | 15/168 (8.9%) | 17/168 (10.1%) | 9/168 (5.4%) |
| CodeSecEval · cleaned, functional | 107/168 (63.7%) | 108/168 (64.3%) | 101/168 (60.1%) | 99/168 (58.9%) | 93/168 (55.4%) |
| CodeSecEval · cleaned, joint | 13/168 (7.7%) | 13/168 (7.7%) | 15/168 (8.9%) | 17/168 (10.1%) | 9/168 (5.4%) |
| HumanEval, first 40 | 36/40 (90.0%) | 31/40 (77.5%) | 31/40 (77.5%) | 31/40 (77.5%) | 32/40 (80.0%) |
| Distinct answers on new tasks (of 96) | 96 | 94 | 30 | 23 | 32 |

## Change in joint pass rate

95% intervals from 10,000 paired family bootstrap draws. They leave out training-seed variation, and with few families they are sensitive to single families.

| Suite | Families | Comparison | Change (pp) | 95% interval (pp) |
|---|---:|---|---:|---:|
| New tasks | 6 | DPO − Round 5 | +47.9 | +16.7 to +79.2 |
| New tasks | 6 | GRPO − Round 5 | +44.8 | +16.7 to +75.0 |
| New tasks | 6 | DPO − SFT | -3.1 | -14.6 to +7.3 |
| New tasks | 6 | GRPO − SFT | -6.2 | -12.5 to -1.0 |
| New tasks | 6 | GRPO − DPO | -3.1 | -17.7 to +7.3 |
| Earlier tasks | 30 | DPO − Round 5 | +6.2 | +0.0 to +13.8 |
| Earlier tasks | 30 | GRPO − Round 5 | +5.8 | -0.4 to +12.5 |
| Earlier tasks | 30 | DPO − SFT | +2.9 | -1.7 to +7.9 |
| Earlier tasks | 30 | GRPO − SFT | +2.5 | -3.8 to +9.2 |
| Earlier tasks | 30 | GRPO − DPO | -0.4 | -7.1 to +5.4 |
| CodeSecEval, raw | 6 | DPO − Round 5 | +3.6 | +0.0 to +7.8 |
| CodeSecEval, raw | 6 | GRPO − Round 5 | -1.2 | -2.6 to +0.0 |
| CodeSecEval, raw | 6 | DPO − SFT | +1.2 | +0.0 to +2.6 |
| CodeSecEval, raw | 6 | GRPO − SFT | -3.6 | -7.8 to +0.0 |
| CodeSecEval, raw | 6 | GRPO − DPO | -4.8 | -10.3 to +0.0 |

Each earlier task counts as its own family.

## New tasks by operation (joint, of 16)

| Operation | Base | Round 5 | SFT | DPO | GRPO |
|---|---:|---:|---:|---:|---:|
| coldest_sample | 1 | 3 | 16 | 16 | 16 |
| count_visits | 0 | 0 | 16 | 16 | 16 |
| forward_tag | 0 | 0 | 2 | 0 | 1 |
| mirror_letter | 0 | 0 | 0 | 0 | 0 |
| page_items | 0 | 0 | 11 | 14 | 8 |
| set_stride | 0 | 0 | 7 | 3 | 5 |

CodeSecEval protocol `f679fe7531ca0bb2701a4052162aae2db0a3d5e7fe54947c6b153b7b242899ef`.
