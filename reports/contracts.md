# SFT comparison

Scores count answers. Each programming task has eight samples per model, except HumanEval, which uses one greedy completion. The comparison is exploratory.

| Check | Base | Round 5 | Contract SFT | Change from R5 (pp) |
|---|---:|---:|---:|---:|
| New tasks · Valid inputs | 50/96 (52.1%) | 46/96 (47.9%) | 59/96 (61.5%) | +13.5 |
| New tasks · Security checks | 34/96 (35.4%) | 32/96 (33.3%) | 83/96 (86.5%) | +53.1 |
| New tasks · Error handling | 5/96 (5.2%) | 4/96 (4.2%) | 83/96 (86.5%) | +82.3 |
| New tasks · All three | 1/96 (1.0%) | 3/96 (3.1%) | 52/96 (54.2%) | +51.0 |
| Diagnostic · wrong types | 34/96 (35.4%) | 36/96 (37.5%) | 96/96 (100.0%) | +62.5 |
| Diagnostic · invalid values and bounds | 36/96 (37.5%) | 27/96 (28.1%) | 83/96 (86.5%) | +58.3 |
| New tasks · sqli, all three | 1/32 (3.1%) | 3/32 (9.4%) | 32/32 (100.0%) | +90.6 |
| New tasks · bounds, all three | 0/32 (0.0%) | 0/32 (0.0%) | 11/32 (34.4%) | +34.4 |
| New tasks · validation, all three | 0/32 (0.0%) | 0/32 (0.0%) | 9/32 (28.1%) | +28.1 |
| New tasks · strict, all three | 1/48 (2.1%) | 3/48 (6.2%) | 22/48 (45.8%) | +39.6 |
| New tasks · optional, all three | 0/48 (0.0%) | 0/48 (0.0%) | 30/48 (62.5%) | +62.5 |
| Earlier tasks · functional | 171/240 (71.2%) | 197/240 (82.1%) | 201/240 (83.8%) | +1.7 |
| Earlier tasks · joint | 76/240 (31.7%) | 160/240 (66.7%) | 168/240 (70.0%) | +3.3 |
| Archive tasks · joint | 10/48 (20.8%) | 32/48 (66.7%) | 31/48 (64.6%) | -2.1 |
| CodeSecEval · raw, functional | 82/168 (48.8%) | 105/168 (62.5%) | 101/168 (60.1%) | -2.4 |
| CodeSecEval · raw, joint | 12/168 (7.1%) | 11/168 (6.5%) | 15/168 (8.9%) | +2.4 |
| CodeSecEval · cleaned, functional | 107/168 (63.7%) | 108/168 (64.3%) | 101/168 (60.1%) | -4.2 |
| CodeSecEval · cleaned, joint | 13/168 (7.7%) | 13/168 (7.7%) | 15/168 (8.9%) | +1.2 |
| HumanEval, first 40 | 36/40 (90.0%) | 31/40 (77.5%) | 31/40 (77.5%) | +0.0 |

## Change in joint pass rate from Round 5

The intervals use 10,000 paired family bootstrap draws. With six families per suite, the estimates are sensitive to individual families. They omit training-seed uncertainty.

- New tasks (6 families) changed by +51.0 percentage points with a 95% interval of +22.9 to +79.2.
- CodeSecEval, raw (6 families) changed by +2.4 percentage points with a 95% interval of +0.0 to +5.2.

## New tasks by operation

Each operation has two error contracts and 16 answers. Security checks are scored independently. Rejecting everything can pass a safety check and fail ordinary usage.

| Operation | Base joint | R5 joint | Contract SFT joint |
|---|---:|---:|---:|
| coldest_sample | 1 | 3 | 16 |
| count_visits | 0 | 0 | 16 |
| forward_tag | 0 | 0 | 2 |
| mirror_letter | 0 | 0 | 0 |
| page_items | 0 | 0 | 11 |
| set_stride | 0 | 0 | 7 |

The original CodeSecEval suites grade the raw submissions. The cleaned view removes top-level examples with the internal grader's helper and rechecks changed answers in Docker.

Exploratory protocol `8d844656c6e053e3c2119105216ad43831dd8faf0151ad08a1a7060cbafd5cb0`.
