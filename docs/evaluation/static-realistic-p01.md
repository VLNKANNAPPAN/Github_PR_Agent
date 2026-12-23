# PR Sentinel evaluation

Provider: offline; model: none

Review mode: static_only.

Cases: 40/40 completed; 0 failed.

TP: 5; FP: 2; FN: 15.

Precision: 0.7143; recall: 0.2500; F1: 0.3704.

Harmless-change false positives: 2.

Detection F1 without severity: 0.3704. Fully correct cases: 0.6000. Safe cases with findings: 1/20.

Median case latency: 3.18s; p95: 5.10s.

Observed provider tokens: 0. Failed transport attempts may consume additional unreported tokens.

Category/path/exact severity must match; changed lines may differ by 2. Matching is one-to-one.

Authored regressions do not establish real-world accuracy. Offline runs measure deterministic tools only.

Additional matched labels beyond static analysis: 0. Source matching does not establish semantic correctness or independent precision.

| Case | Status | TP | FP | FN | Tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| change_01_a | completed | 0 | 0 | 1 | 0 |
| change_01_b | completed | 0 | 0 | 0 | 0 |
| change_02_a | completed | 1 | 0 | 0 | 0 |
| change_02_b | completed | 0 | 0 | 0 | 0 |
| change_03_a | completed | 0 | 0 | 1 | 0 |
| change_03_b | completed | 0 | 0 | 0 | 0 |
| change_04_a | completed | 1 | 0 | 0 | 0 |
| change_04_b | completed | 0 | 0 | 0 | 0 |
| change_05_a | completed | 1 | 0 | 0 | 0 |
| change_05_b | completed | 0 | 2 | 0 | 0 |
| change_06_a | completed | 1 | 0 | 0 | 0 |
| change_06_b | completed | 0 | 0 | 0 | 0 |
| change_07_a | completed | 0 | 0 | 1 | 0 |
| change_07_b | completed | 0 | 0 | 0 | 0 |
| change_08_a | completed | 0 | 0 | 1 | 0 |
| change_08_b | completed | 0 | 0 | 0 | 0 |
| change_09_a | completed | 0 | 0 | 1 | 0 |
| change_09_b | completed | 0 | 0 | 0 | 0 |
| change_10_a | completed | 0 | 0 | 1 | 0 |
| change_10_b | completed | 0 | 0 | 0 | 0 |
| change_11_a | completed | 0 | 0 | 1 | 0 |
| change_11_b | completed | 0 | 0 | 0 | 0 |
| change_12_a | completed | 0 | 0 | 1 | 0 |
| change_12_b | completed | 0 | 0 | 0 | 0 |
| change_13_a | completed | 0 | 0 | 1 | 0 |
| change_13_b | completed | 0 | 0 | 0 | 0 |
| change_14_a | completed | 0 | 0 | 1 | 0 |
| change_14_b | completed | 0 | 0 | 0 | 0 |
| change_15_a | completed | 0 | 0 | 1 | 0 |
| change_15_b | completed | 0 | 0 | 0 | 0 |
| change_16_a | completed | 0 | 0 | 1 | 0 |
| change_16_b | completed | 0 | 0 | 0 | 0 |
| change_17_a | completed | 0 | 0 | 1 | 0 |
| change_17_b | completed | 0 | 0 | 0 | 0 |
| change_18_a | completed | 0 | 0 | 1 | 0 |
| change_18_b | completed | 0 | 0 | 0 | 0 |
| change_19_a | completed | 0 | 0 | 1 | 0 |
| change_19_b | completed | 0 | 0 | 0 | 0 |
| change_20_a | completed | 1 | 0 | 0 | 0 |
| change_20_b | completed | 0 | 0 | 0 | 0 |

## Finding origins (strict authored-label matching)

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| additional_model | 0 | 0 | 20 | 0.0000 | 0.0000 | 0.0000 |
| static | 5 | 2 | 15 | 0.7143 | 0.2500 | 0.3704 |
| union | 5 | 2 | 15 | 0.7143 | 0.2500 | 0.3704 |

## Model combinations

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| unavailable | 5 | 2 | 15 | 0.7143 | 0.2500 | 0.3704 |
