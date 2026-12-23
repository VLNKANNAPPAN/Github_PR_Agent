# PR Sentinel evaluation

Provider: offline; model: none

Review mode: static_only.

Cases: 200/200 completed; 0 failed.

TP: 6; FP: 4; FN: 94.

Precision: 0.6000; recall: 0.0600; F1: 0.1091.

Harmless-change false positives: 3.

Detection F1 without severity: 0.1273. Fully correct cases: 0.5200. Safe cases with findings: 2/100.

Median case latency: 1.89s; p95: 4.57s.

Observed provider tokens: 0. Failed transport attempts may consume additional unreported tokens.

Category/path/exact severity must match; changed lines may differ by 2. Matching is one-to-one.

Authored regressions do not establish real-world accuracy. Offline runs measure deterministic tools only.

Additional matched labels beyond static analysis: 0. Source matching does not establish semantic correctness or independent precision.

| Case | Status | TP | FP | FN | Tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| sample_00ca01745c660b6f | completed | 0 | 0 | 0 | 0 |
| sample_0265d9fbf961d196 | completed | 0 | 0 | 1 | 0 |
| sample_041a3d798e27fd0d | completed | 0 | 0 | 0 | 0 |
| sample_04e12c322c0ddeb5 | completed | 0 | 0 | 0 | 0 |
| sample_05735950278ac829 | completed | 0 | 0 | 1 | 0 |
| sample_05a33a90f275dc37 | completed | 0 | 1 | 1 | 0 |
| sample_071bc6c580076b7d | completed | 0 | 0 | 1 | 0 |
| sample_0a929fd5dace94ca | completed | 0 | 0 | 1 | 0 |
| sample_0e11e2aa1ca0dc7f | completed | 0 | 0 | 1 | 0 |
| sample_121132c7b830cbaa | completed | 0 | 0 | 0 | 0 |
| sample_148dfa2d33bba718 | completed | 0 | 0 | 1 | 0 |
| sample_16eda7c85ef5ecd9 | completed | 0 | 0 | 0 | 0 |
| sample_175c6e179d90cd07 | completed | 0 | 0 | 0 | 0 |
| sample_1ad1bb25c0828e29 | completed | 0 | 0 | 1 | 0 |
| sample_1b05d1f0c7186d2d | completed | 0 | 0 | 1 | 0 |
| sample_1b3ef09a57fe6391 | completed | 0 | 0 | 0 | 0 |
| sample_1cf019bfd4f9ddc8 | completed | 0 | 0 | 0 | 0 |
| sample_1f967e9f0c56b57a | completed | 1 | 0 | 0 | 0 |
| sample_21f78ffebf58e556 | completed | 0 | 0 | 1 | 0 |
| sample_22e70b9c12d71bbe | completed | 0 | 0 | 0 | 0 |
| sample_2329367fc0a56663 | completed | 0 | 0 | 1 | 0 |
| sample_2380b0cfebf52d2d | completed | 1 | 0 | 0 | 0 |
| sample_24eeaca16cfa87c0 | completed | 0 | 0 | 0 | 0 |
| sample_25e63bdd44e4f9f5 | completed | 0 | 0 | 1 | 0 |
| sample_26c9551349981f37 | completed | 0 | 0 | 0 | 0 |
| sample_276635661ba06786 | completed | 0 | 0 | 0 | 0 |
| sample_2c5adc613c42e812 | completed | 1 | 0 | 0 | 0 |
| sample_2cf76f452de95bd1 | completed | 0 | 0 | 0 | 0 |
| sample_2ed90142ad6c89c8 | completed | 0 | 0 | 0 | 0 |
| sample_30e5387b8def9653 | completed | 0 | 0 | 0 | 0 |
| sample_325b2c4912a3faef | completed | 0 | 0 | 1 | 0 |
| sample_3330e88435fe8d17 | completed | 0 | 0 | 1 | 0 |
| sample_35798c212c6683a1 | completed | 0 | 0 | 1 | 0 |
| sample_35cef8f8958fef1d | completed | 0 | 0 | 0 | 0 |
| sample_378557f716054eed | completed | 0 | 0 | 0 | 0 |
| sample_38c6656a6dddba68 | completed | 0 | 0 | 0 | 0 |
| sample_392ab660d2a689b6 | completed | 0 | 0 | 1 | 0 |
| sample_3957452c06b45f17 | completed | 0 | 0 | 1 | 0 |
| sample_3a6a611c303c69be | completed | 1 | 0 | 0 | 0 |
| sample_3c8f78b5b0e39b1b | completed | 0 | 0 | 1 | 0 |
| sample_3f0ec6068f5dcb33 | completed | 0 | 0 | 1 | 0 |
| sample_4292467329a2b9fe | completed | 0 | 0 | 0 | 0 |
| sample_436c972fee9d2e07 | completed | 1 | 0 | 0 | 0 |
| sample_4571f2fbe823a97a | completed | 0 | 0 | 1 | 0 |
| sample_45aa059d4ae0ad7b | completed | 0 | 0 | 0 | 0 |
| sample_467ed5b7e226efcb | completed | 0 | 0 | 0 | 0 |
| sample_46a2b8d8b362c1e7 | completed | 0 | 0 | 0 | 0 |
| sample_487e3efae11ef132 | completed | 0 | 0 | 1 | 0 |
| sample_48ceaeeceeeb869f | completed | 0 | 0 | 1 | 0 |
| sample_4a0ecd1da170bfda | completed | 0 | 0 | 1 | 0 |
| sample_4a631143ce628eef | completed | 0 | 0 | 0 | 0 |
| sample_4b167278ddf9d2ae | completed | 0 | 0 | 1 | 0 |
| sample_4f4f06e2775bda46 | completed | 0 | 0 | 1 | 0 |
| sample_4f8b163b6394ddd3 | completed | 0 | 0 | 1 | 0 |
| sample_5063be6ec1c5c6bd | completed | 0 | 0 | 0 | 0 |
| sample_5089709ef414990e | completed | 0 | 0 | 1 | 0 |
| sample_51c41ce2bf890e41 | completed | 0 | 0 | 1 | 0 |
| sample_53727a869511b736 | completed | 0 | 0 | 1 | 0 |
| sample_543c292b520c8a42 | completed | 0 | 0 | 0 | 0 |
| sample_559e5cab2e95929d | completed | 0 | 0 | 1 | 0 |
| sample_55ad3bfaf9a16b94 | completed | 0 | 0 | 0 | 0 |
| sample_56a3870291fdb1da | completed | 0 | 0 | 0 | 0 |
| sample_57c4ffb210753d36 | completed | 0 | 0 | 0 | 0 |
| sample_5918935a69d586ce | completed | 0 | 0 | 1 | 0 |
| sample_591ab32fb120a029 | completed | 0 | 0 | 1 | 0 |
| sample_599f8e023a155923 | completed | 0 | 0 | 1 | 0 |
| sample_59abcb4ab1c3fc35 | completed | 0 | 0 | 1 | 0 |
| sample_5b2ccb7b61f97641 | completed | 0 | 0 | 0 | 0 |
| sample_5b8f2a8163755ad9 | completed | 0 | 0 | 1 | 0 |
| sample_5de40cb0170221fb | completed | 0 | 0 | 0 | 0 |
| sample_5e3354e7ace20392 | completed | 0 | 0 | 1 | 0 |
| sample_5e9e118f1d10e327 | completed | 0 | 0 | 1 | 0 |
| sample_603d58359ed1b17e | completed | 0 | 1 | 0 | 0 |
| sample_629f0cafba4fa2dd | completed | 0 | 0 | 0 | 0 |
| sample_6406ed2e88b1c205 | completed | 0 | 0 | 1 | 0 |
| sample_65fbaa040b0543e0 | completed | 0 | 0 | 0 | 0 |
| sample_6639c258f16a43c6 | completed | 0 | 0 | 1 | 0 |
| sample_67a8fe61b46b08a2 | completed | 0 | 0 | 1 | 0 |
| sample_6c0d1000b404a6c0 | completed | 0 | 0 | 0 | 0 |
| sample_6d8336e8a0e86952 | completed | 0 | 0 | 0 | 0 |
| sample_6e234ba532e979d2 | completed | 0 | 0 | 0 | 0 |
| sample_6ffb9f5b6e28664d | completed | 0 | 0 | 0 | 0 |
| sample_702655be293d1151 | completed | 0 | 0 | 1 | 0 |
| sample_721926ed055c6cd9 | completed | 0 | 0 | 0 | 0 |
| sample_72728855a4c64fe4 | completed | 0 | 0 | 0 | 0 |
| sample_72b96988636eb569 | completed | 0 | 0 | 0 | 0 |
| sample_73570cc5c9e414e7 | completed | 0 | 0 | 0 | 0 |
| sample_75c19492ac1a73ce | completed | 0 | 0 | 0 | 0 |
| sample_775d920c30ce4f33 | completed | 0 | 0 | 0 | 0 |
| sample_7849e21e959a3336 | completed | 0 | 0 | 1 | 0 |
| sample_78977fc7481b9001 | completed | 0 | 0 | 1 | 0 |
| sample_7a64faf876f144ed | completed | 0 | 0 | 1 | 0 |
| sample_7a8e3c27de83cf26 | completed | 0 | 0 | 0 | 0 |
| sample_7bcd131471a28294 | completed | 0 | 0 | 1 | 0 |
| sample_7c2cffae5314505d | completed | 0 | 0 | 1 | 0 |
| sample_7cf7582ee7b461d9 | completed | 0 | 0 | 1 | 0 |
| sample_7e1abd7ff5348746 | completed | 0 | 0 | 1 | 0 |
| sample_7fdf56d2a779d9c4 | completed | 0 | 0 | 0 | 0 |
| sample_8224202115090380 | completed | 0 | 0 | 1 | 0 |
| sample_8267ea80348aee76 | completed | 0 | 0 | 0 | 0 |
| sample_82bf2f6ac629028f | completed | 0 | 0 | 0 | 0 |
| sample_836ecda77b7423d3 | completed | 0 | 0 | 0 | 0 |
| sample_8579edd56292d964 | completed | 0 | 0 | 1 | 0 |
| sample_8700993ffc3dd7e3 | completed | 0 | 0 | 1 | 0 |
| sample_885ff4a5b71b32e8 | completed | 0 | 0 | 1 | 0 |
| sample_88b3f83840cbaa74 | completed | 0 | 0 | 1 | 0 |
| sample_8a3243a3f71ec5d6 | completed | 0 | 0 | 1 | 0 |
| sample_8a3bc9ada1227661 | completed | 0 | 0 | 1 | 0 |
| sample_8c52a3125abc31ac | completed | 0 | 0 | 1 | 0 |
| sample_8d2981debe4d037b | completed | 0 | 0 | 0 | 0 |
| sample_8f7a9389fc7d68c8 | completed | 0 | 0 | 0 | 0 |
| sample_8f9abcf73c35ff52 | completed | 0 | 0 | 1 | 0 |
| sample_93b505ad679b16ae | completed | 0 | 0 | 0 | 0 |
| sample_9426f669717ad204 | completed | 0 | 0 | 0 | 0 |
| sample_9437ca4e40b0a479 | completed | 0 | 0 | 1 | 0 |
| sample_95c4b243447d7e8b | completed | 0 | 0 | 0 | 0 |
| sample_9737cf0fe7eee0f8 | completed | 0 | 0 | 0 | 0 |
| sample_980b2e0cfbfeef47 | completed | 0 | 0 | 0 | 0 |
| sample_99d089d8d6dd72e8 | completed | 0 | 2 | 0 | 0 |
| sample_9ba5c64171fb61aa | completed | 0 | 0 | 0 | 0 |
| sample_9e3cf86ae466df50 | completed | 0 | 0 | 0 | 0 |
| sample_9e8c452ecd8f39ca | completed | 0 | 0 | 0 | 0 |
| sample_a197e2d4df1fc4ff | completed | 0 | 0 | 0 | 0 |
| sample_a34a4219dc9d2853 | completed | 0 | 0 | 1 | 0 |
| sample_a394c3ffae01b5d9 | completed | 0 | 0 | 0 | 0 |
| sample_a4544efba11490c8 | completed | 0 | 0 | 1 | 0 |
| sample_a45933ee65c6dd8c | completed | 0 | 0 | 1 | 0 |
| sample_a511bd163bc6a1ea | completed | 1 | 0 | 0 | 0 |
| sample_a6a96e4ed27ccc6b | completed | 0 | 0 | 0 | 0 |
| sample_acf4ee6b8b8adeb6 | completed | 0 | 0 | 0 | 0 |
| sample_ad507ff96a597b54 | completed | 0 | 0 | 0 | 0 |
| sample_af52f9d50e553750 | completed | 0 | 0 | 0 | 0 |
| sample_af99cc8acaae0095 | completed | 0 | 0 | 0 | 0 |
| sample_b02db38052b392a8 | completed | 0 | 0 | 1 | 0 |
| sample_b56d53d79652dc33 | completed | 0 | 0 | 1 | 0 |
| sample_b60cf55822933d6f | completed | 0 | 0 | 1 | 0 |
| sample_b7577e50479d6425 | completed | 0 | 0 | 1 | 0 |
| sample_b7591f91dc90b5c6 | completed | 0 | 0 | 1 | 0 |
| sample_b79464dcf348f9b9 | completed | 0 | 0 | 1 | 0 |
| sample_b7e24b81f224addd | completed | 0 | 0 | 1 | 0 |
| sample_b80a3f5ddb4f04f5 | completed | 0 | 0 | 1 | 0 |
| sample_bb090b02677d85b2 | completed | 0 | 0 | 0 | 0 |
| sample_bb644c0d49c437a6 | completed | 0 | 0 | 0 | 0 |
| sample_bede7cb4a0e61ba2 | completed | 0 | 0 | 0 | 0 |
| sample_bee8c6b1b9d4e068 | completed | 0 | 0 | 0 | 0 |
| sample_bf83ff260154a04b | completed | 0 | 0 | 0 | 0 |
| sample_c00ffe45a6da1dca | completed | 0 | 0 | 0 | 0 |
| sample_c13ba260edb63ff6 | completed | 0 | 0 | 1 | 0 |
| sample_c1c7e948192df9c6 | completed | 0 | 0 | 0 | 0 |
| sample_c28d2f33e6f03257 | completed | 0 | 0 | 1 | 0 |
| sample_c40bb480e7041974 | completed | 0 | 0 | 1 | 0 |
| sample_c50abe75165af32b | completed | 0 | 0 | 1 | 0 |
| sample_c735f81fedd9ac64 | completed | 0 | 0 | 0 | 0 |
| sample_c8bcf5f8b6d74871 | completed | 0 | 0 | 0 | 0 |
| sample_cb1fba2570a76bb4 | completed | 0 | 0 | 0 | 0 |
| sample_cb529d86935ba8f0 | completed | 0 | 0 | 0 | 0 |
| sample_cc4352ede62063bd | completed | 0 | 0 | 0 | 0 |
| sample_cd522acfc3f08d55 | completed | 0 | 0 | 1 | 0 |
| sample_cea9fa1537c80a1b | completed | 0 | 0 | 0 | 0 |
| sample_cf735b71fae892c8 | completed | 0 | 0 | 1 | 0 |
| sample_d2970c915a1b9d7f | completed | 0 | 0 | 0 | 0 |
| sample_d3bb2e906b7f4534 | completed | 0 | 0 | 1 | 0 |
| sample_d3f076f50700cb40 | completed | 0 | 0 | 0 | 0 |
| sample_d5f1a80abf401ee4 | completed | 0 | 0 | 0 | 0 |
| sample_d5f6c37d2cc4052a | completed | 0 | 0 | 1 | 0 |
| sample_d604110e86fd8e72 | completed | 0 | 0 | 1 | 0 |
| sample_d6db454d6c5fe283 | completed | 0 | 0 | 0 | 0 |
| sample_d725a5f9af591468 | completed | 0 | 0 | 1 | 0 |
| sample_d784b8d91119ec84 | completed | 0 | 0 | 0 | 0 |
| sample_d945857674cbddf7 | completed | 0 | 0 | 1 | 0 |
| sample_dcb73b91c0d3a694 | completed | 0 | 0 | 0 | 0 |
| sample_dfaa204cd9a20d43 | completed | 0 | 0 | 0 | 0 |
| sample_e38f4fac426c2871 | completed | 0 | 0 | 1 | 0 |
| sample_e3dcc974f6a682b4 | completed | 0 | 0 | 1 | 0 |
| sample_e44eb073274e15cd | completed | 0 | 0 | 1 | 0 |
| sample_e5b0588e5c1b15e8 | completed | 0 | 0 | 1 | 0 |
| sample_e6392d9cc3b2ed14 | completed | 0 | 0 | 0 | 0 |
| sample_e7258ff1fdafd48e | completed | 0 | 0 | 0 | 0 |
| sample_e73c6cf289a44ddd | completed | 0 | 0 | 1 | 0 |
| sample_eb69fa575b5ef54e | completed | 0 | 0 | 1 | 0 |
| sample_edc493faf5409182 | completed | 0 | 0 | 1 | 0 |
| sample_eec93b42886e62ab | completed | 0 | 0 | 1 | 0 |
| sample_eee98c8716ef47b6 | completed | 0 | 0 | 0 | 0 |
| sample_eeeef8eaa5c804f4 | completed | 0 | 0 | 1 | 0 |
| sample_ef9c0267fe0c9afc | completed | 0 | 0 | 1 | 0 |
| sample_f0220fcd97e9c451 | completed | 0 | 0 | 0 | 0 |
| sample_f05867c7d2714e28 | completed | 0 | 0 | 1 | 0 |
| sample_f0e202389a7ee78d | completed | 0 | 0 | 1 | 0 |
| sample_f0f8b83468531e21 | completed | 0 | 0 | 0 | 0 |
| sample_f23c490fa7b236e4 | completed | 0 | 0 | 1 | 0 |
| sample_f3060bcea6e57d3f | completed | 0 | 0 | 0 | 0 |
| sample_f39cdb86634a397f | completed | 0 | 0 | 0 | 0 |
| sample_f4db5921ba18c290 | completed | 0 | 0 | 0 | 0 |
| sample_f6571bdc3225b6e8 | completed | 0 | 0 | 0 | 0 |
| sample_f74a0802d497ffb9 | completed | 0 | 0 | 0 | 0 |
| sample_f7652431fa8c5dee | completed | 0 | 0 | 0 | 0 |
| sample_f7c3d6a0aae17853 | completed | 0 | 0 | 0 | 0 |
| sample_fa500db85516bdf1 | completed | 0 | 0 | 0 | 0 |
| sample_fc424d3fcbf2e9c2 | completed | 0 | 0 | 0 | 0 |
| sample_fd69b5ee9d5242a8 | completed | 0 | 0 | 1 | 0 |

## Finding origins (strict authored-label matching)

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| additional_model | 0 | 0 | 100 | 0.0000 | 0.0000 | 0.0000 |
| static | 6 | 4 | 94 | 0.6000 | 0.0600 | 0.1091 |
| union | 6 | 4 | 94 | 0.6000 | 0.0600 | 0.1091 |

## Model combinations

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| unavailable | 6 | 4 | 94 | 0.6000 | 0.0600 | 0.1091 |

## Languages

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| javascript | 0 | 0 | 10 | 0.0000 | 0.0000 | 0.0000 |
| python | 6 | 4 | 74 | 0.6000 | 0.0750 | 0.1333 |
| typescript | 0 | 0 | 10 | 0.0000 | 0.0000 | 0.0000 |

## Evaluation splits

| Slice | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| development | 5 | 4 | 54 | 0.5556 | 0.0847 | 0.1471 |
| holdout | 0 | 0 | 27 | 0.0000 | 0.0000 | 0.0000 |
| validation | 1 | 0 | 13 | 1.0000 | 0.0714 | 0.1333 |
