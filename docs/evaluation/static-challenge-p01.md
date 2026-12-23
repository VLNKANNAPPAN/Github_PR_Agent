# PR Sentinel evaluation

Provider: offline; model: none

Review mode: static_only.

Cases: 40/40 completed; 0 failed.

TP: 20; FP: 0; FN: 0.

Precision: 1.0000; recall: 1.0000; F1: 1.0000.

Harmless-change false positives: 0.

Detection F1 without severity: 1.0000. Fully correct cases: 1.0000. Safe cases with findings: 0/20.

Median case latency: 3.18s; p95: 5.09s.

Observed provider tokens: 0. Failed transport attempts may consume additional unreported tokens.

Category/path/exact severity must match; changed lines may differ by 2. Matching is one-to-one.

Authored regressions do not establish real-world accuracy. Offline runs measure deterministic tools only.

Additional matched labels beyond static analysis: 0. Source matching does not establish semantic correctness or independent precision.

| Case | Status | TP | FP | FN | Tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| pair_01_a | completed | 1 | 0 | 0 | 0 |
| pair_01_b | completed | 0 | 0 | 0 | 0 |
| pair_02_a | completed | 1 | 0 | 0 | 0 |
| pair_02_b | completed | 0 | 0 | 0 | 0 |
| pair_03_a | completed | 1 | 0 | 0 | 0 |
| pair_03_b | completed | 0 | 0 | 0 | 0 |
| pair_04_a | completed | 1 | 0 | 0 | 0 |
| pair_04_b | completed | 0 | 0 | 0 | 0 |
| pair_05_a | completed | 1 | 0 | 0 | 0 |
| pair_05_b | completed | 0 | 0 | 0 | 0 |
| pair_06_a | completed | 1 | 0 | 0 | 0 |
| pair_06_b | completed | 0 | 0 | 0 | 0 |
| pair_07_a | completed | 1 | 0 | 0 | 0 |
| pair_07_b | completed | 0 | 0 | 0 | 0 |
| pair_08_a | completed | 1 | 0 | 0 | 0 |
| pair_08_b | completed | 0 | 0 | 0 | 0 |
| pair_09_a | completed | 1 | 0 | 0 | 0 |
| pair_09_b | completed | 0 | 0 | 0 | 0 |
| pair_10_a | completed | 1 | 0 | 0 | 0 |
| pair_10_b | completed | 0 | 0 | 0 | 0 |
| pair_11_a | completed | 1 | 0 | 0 | 0 |
| pair_11_b | completed | 0 | 0 | 0 | 0 |
| pair_12_a | completed | 1 | 0 | 0 | 0 |
| pair_12_b | completed | 0 | 0 | 0 | 0 |
| pair_13_a | completed | 1 | 0 | 0 | 0 |
| pair_13_b | completed | 0 | 0 | 0 | 0 |
| pair_14_a | completed | 1 | 0 | 0 | 0 |
| pair_14_b | completed | 0 | 0 | 0 | 0 |
| pair_15_a | completed | 1 | 0 | 0 | 0 |
| pair_15_b | completed | 0 | 0 | 0 | 0 |
| pair_16_a | completed | 1 | 0 | 0 | 0 |
| pair_16_b | completed | 0 | 0 | 0 | 0 |
| pair_17_a | completed | 1 | 0 | 0 | 0 |
| pair_17_b | completed | 0 | 0 | 0 | 0 |
| pair_18_a | completed | 1 | 0 | 0 | 0 |
| pair_18_b | completed | 0 | 0 | 0 | 0 |
| pair_19_a | completed | 1 | 0 | 0 | 0 |
| pair_19_b | completed | 0 | 0 | 0 | 0 |
| pair_20_a | completed | 1 | 0 | 0 | 0 |
| pair_20_b | completed | 0 | 0 | 0 | 0 |

## Finding origins (strict authored-label matching)

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| additional_model | 0 | 0 | 20 | 0.0000 | 0.0000 | 0.0000 |
| static | 20 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| union | 20 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |

## Model combinations

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| unavailable | 20 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
