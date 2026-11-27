# PR Sentinel evaluation

Provider: groq; model: openai/gpt-oss-120b

Cases: 0/40 completed; 40 failed.

TP: 5; FP: 2; FN: 15.

Precision: 0.7143; recall: 0.2500; F1: 0.3704.

Harmless-change false positives: 2.

Detection F1 without severity: 0.3704. Fully correct cases: 0.0000. Safe cases with findings: 1/20.

Median case latency: 0.84s; p95: 1.38s.

Observed provider tokens: 0. Failed transport attempts may consume additional unreported tokens.

Category/path/exact severity must match; changed lines may differ by 2. Matching is one-to-one.

Authored regressions do not establish real-world accuracy. Offline runs measure deterministic tools only.

| Case | Status | TP | FP | FN | Tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| change_01_a | failed | 0 | 0 | 1 | 0 |
| change_01_b | failed | 0 | 0 | 0 | 0 |
| change_02_a | failed | 1 | 0 | 0 | 0 |
| change_02_b | failed | 0 | 0 | 0 | 0 |
| change_03_a | failed | 0 | 0 | 1 | 0 |
| change_03_b | failed | 0 | 0 | 0 | 0 |
| change_04_a | failed | 1 | 0 | 0 | 0 |
| change_04_b | failed | 0 | 0 | 0 | 0 |
| change_05_a | failed | 1 | 0 | 0 | 0 |
| change_05_b | failed | 0 | 2 | 0 | 0 |
| change_06_a | failed | 1 | 0 | 0 | 0 |
| change_06_b | failed | 0 | 0 | 0 | 0 |
| change_07_a | failed | 0 | 0 | 1 | 0 |
| change_07_b | failed | 0 | 0 | 0 | 0 |
| change_08_a | failed | 0 | 0 | 1 | 0 |
| change_08_b | failed | 0 | 0 | 0 | 0 |
| change_09_a | failed | 0 | 0 | 1 | 0 |
| change_09_b | failed | 0 | 0 | 0 | 0 |
| change_10_a | failed | 0 | 0 | 1 | 0 |
| change_10_b | failed | 0 | 0 | 0 | 0 |
| change_11_a | failed | 0 | 0 | 1 | 0 |
| change_11_b | failed | 0 | 0 | 0 | 0 |
| change_12_a | failed | 0 | 0 | 1 | 0 |
| change_12_b | failed | 0 | 0 | 0 | 0 |
| change_13_a | failed | 0 | 0 | 1 | 0 |
| change_13_b | failed | 0 | 0 | 0 | 0 |
| change_14_a | failed | 0 | 0 | 1 | 0 |
| change_14_b | failed | 0 | 0 | 0 | 0 |
| change_15_a | failed | 0 | 0 | 1 | 0 |
| change_15_b | failed | 0 | 0 | 0 | 0 |
| change_16_a | failed | 0 | 0 | 1 | 0 |
| change_16_b | failed | 0 | 0 | 0 | 0 |
| change_17_a | failed | 0 | 0 | 1 | 0 |
| change_17_b | failed | 0 | 0 | 0 | 0 |
| change_18_a | failed | 0 | 0 | 1 | 0 |
| change_18_b | failed | 0 | 0 | 0 | 0 |
| change_19_a | failed | 0 | 0 | 1 | 0 |
| change_19_b | failed | 0 | 0 | 0 | 0 |
| change_20_a | failed | 1 | 0 | 0 | 0 |
| change_20_b | failed | 0 | 0 | 0 | 0 |
