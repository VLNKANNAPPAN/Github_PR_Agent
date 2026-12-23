# PR Sentinel evaluation

Provider: offline; model: none

Review mode: static_only.

Cases: 15/15 completed; 0 failed.

TP: 9; FP: 0; FN: 5.

Precision: 1.0000; recall: 0.6429; F1: 0.7826.

Harmless-change false positives: 0.

Detection F1 without severity: 0.7826. Fully correct cases: 0.6667. Safe cases with findings: 0/1.

Median case latency: 2.05s; p95: 3.59s.

Observed provider tokens: 0. Failed transport attempts may consume additional unreported tokens.

Category/path/exact severity must match; changed lines may differ by 2. Matching is one-to-one.

Authored regressions do not establish real-world accuracy. Offline runs measure deterministic tools only.

Additional matched labels beyond static analysis: 0. Source matching does not establish semantic correctness or independent precision.

| Case | Status | TP | FP | FN | Tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| 01_sql_injection | completed | 1 | 0 | 0 | 0 |
| 02_hardcoded_key | completed | 1 | 0 | 0 | 0 |
| 03_missing_null_check | completed | 1 | 0 | 0 | 0 |
| 04_off_by_one | completed | 1 | 0 | 0 | 0 |
| 05_loop_boundary | completed | 1 | 0 | 0 | 0 |
| 06_unhandled_exception | completed | 0 | 0 | 1 | 0 |
| 07_unsafe_deserialization | completed | 1 | 0 | 0 | 0 |
| 08_input_validation | completed | 0 | 0 | 1 | 0 |
| 09_resource_leak | completed | 1 | 0 | 0 | 0 |
| 10_authentication | completed | 0 | 0 | 1 | 0 |
| 11_plaintext_password | completed | 1 | 0 | 0 | 0 |
| 12_conditional_logic | completed | 0 | 0 | 1 | 0 |
| 13_authorization | completed | 0 | 0 | 1 | 0 |
| 14_empty_edge_case | completed | 1 | 0 | 0 | 0 |
| 15_harmless | completed | 0 | 0 | 0 | 0 |

## Finding origins (strict authored-label matching)

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| additional_model | 0 | 0 | 14 | 0.0000 | 0.0000 | 0.0000 |
| static | 9 | 0 | 5 | 1.0000 | 0.6429 | 0.7826 |
| union | 9 | 0 | 5 | 1.0000 | 0.6429 | 0.7826 |

## Model combinations

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| unavailable | 9 | 0 | 5 | 1.0000 | 0.6429 | 0.7826 |
