# PR Sentinel evaluation

Provider: groq; model: openai/gpt-oss-120b

Cases: 15/15 completed; 0 failed.

TP: 12; FP: 3; FN: 2.

Precision: 0.8000; recall: 0.8571; F1: 0.8276.

Harmless-change false positives: 0.

Detection F1 without severity: 0.8276. Fully correct cases: 0.8000. Safe cases with findings: 0/1.

Median case latency: 50.06s; p95: 58.69s.

Observed provider tokens: 91002. Failed transport attempts may consume additional unreported tokens.

Category/path/exact severity must match; changed lines may differ by 2. Matching is one-to-one.

Authored regressions do not establish real-world accuracy. Offline runs measure deterministic tools only.

| Case | Status | TP | FP | FN | Tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| 01_sql_injection | completed | 1 | 0 | 0 | 5978 |
| 02_hardcoded_key | completed | 1 | 0 | 0 | 5616 |
| 03_missing_null_check | completed | 1 | 1 | 0 | 6805 |
| 04_off_by_one | completed | 1 | 0 | 0 | 5450 |
| 05_loop_boundary | completed | 1 | 0 | 0 | 5733 |
| 06_unhandled_exception | completed | 1 | 0 | 0 | 5982 |
| 07_unsafe_deserialization | completed | 1 | 0 | 0 | 5691 |
| 08_input_validation | completed | 0 | 1 | 1 | 6554 |
| 09_resource_leak | completed | 1 | 0 | 0 | 5884 |
| 10_authentication | completed | 1 | 0 | 0 | 6457 |
| 11_plaintext_password | completed | 1 | 0 | 0 | 6208 |
| 12_conditional_logic | completed | 1 | 0 | 0 | 6254 |
| 13_authorization | completed | 0 | 1 | 1 | 7706 |
| 14_empty_edge_case | completed | 1 | 0 | 0 | 5550 |
| 15_harmless | completed | 0 | 0 | 0 | 5134 |
