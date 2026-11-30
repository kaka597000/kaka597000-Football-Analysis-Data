# 控球回合非点球 xG 复盘

四项指标的首阶段目标依次为 20%、40%、65% 和 70%。命中率按各项有效分母计算。大小球按同一实盘线严格计全赢，走盘从有效分母剔除。胜平负使用封存方向。

## 全批结果

| 样本 | 轨道 | 计划 | 核定赛果 | 第一比分 | 展示三比分 | 胜平负 | 实盘大小球 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| selection | B0 | 1752 | 1752 | 238/1752 (13.6%) | 574/1752 (32.8%) | 962/1752 (54.9%) | 1051/1752 (60.0%) |
| selection | sharp | 1752 | 1752 | 247/1751 (14.1%) | 600/1751 (34.3%) | 959/1751 (54.8%) | 1057/1751 (60.4%) |
| supplementary | sum | 1826 | 1826 | 211/1826 (11.6%) | 572/1826 (31.3%) | 863/1826 (47.3%) | 0/0 (—) |
| supplementary | pos | 1826 | 1826 | 212/1826 (11.6%) | 573/1826 (31.4%) | 862/1826 (47.2%) | 0/0 (—) |
| supplementary | B0 | 1826 | 1826 | 0/0 (—) | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| supplementary | sharp | 1826 | 1826 | 0/0 (—) | 0/0 (—) | 0/0 (—) | 0/0 (—) |
| 2025-26 | B0 | 1752 | 1752 | 228/1752 (13.0%) | 598/1752 (34.1%) | 934/1752 (53.3%) | 1021/1752 (58.3%) |
| 2025-26 | sharp | 1752 | 1752 | 230/1752 (13.1%) | 614/1752 (35.0%) | 938/1752 (53.5%) | 1017/1752 (58.0%) |
| 2026-27 | B0 | 500 | 500 | 63/500 (12.6%) | 161/500 (32.2%) | 281/500 (56.2%) | 301/500 (60.2%) |
| 2026-27 | sharp | 500 | 500 | 64/498 (12.9%) | 164/498 (32.9%) | 279/498 (56.0%) | 304/498 (61.0%) |
| certified_archive | B0 | 86 | 86 | 11/86 (12.8%) | 19/86 (22.1%) | 42/86 (48.8%) | 49/82 (59.8%) |
| certified_archive | sharp | 86 | 86 | 12/86 (14.0%) | 19/86 (22.1%) | 42/86 (48.8%) | 49/82 (59.8%) |
| certified_archive · big_five | B0 | 45 | 45 | 5/45 (11.1%) | 10/45 (22.2%) | 25/45 (55.6%) | 23/44 (52.3%) |
| certified_archive · big_five | sharp | 45 | 45 | 6/45 (13.3%) | 10/45 (22.2%) | 25/45 (55.6%) | 23/44 (52.3%) |
| certified_archive · quarter_lines | B0 | 47 | 47 | 7/47 (14.9%) | 11/47 (23.4%) | 23/47 (48.9%) | 31/47 (66.0%) |
| certified_archive · quarter_lines | sharp | 47 | 47 | 7/47 (14.9%) | 10/47 (21.3%) | 23/47 (48.9%) | 31/47 (66.0%) |
| certified_archive · big_five_quarter_lines | B0 | 25 | 25 | 3/25 (12.0%) | 5/25 (20.0%) | 12/25 (48.0%) | 15/25 (60.0%) |
| certified_archive · big_five_quarter_lines | sharp | 25 | 25 | 3/25 (12.0%) | 5/25 (20.0%) | 12/25 (48.0%) | 15/25 (60.0%) |

评估状态 `PARTIALLY_REJECTED_NO_FEATURE_TRIGGER`。

## 候选触发诊断

触发场次取至少一队使用原生射门与控球数据的比赛。整场回退以比赛计，球队原因以未触发的球队侧计。

| 窗口 | 分组 | 状态 | 触发 / 总场次 | 触发率 | 整场回退 | 封存球队侧原因 | 未记录原因的球队侧 | 范围外场次 |
| --- | --- | --- | ---: | ---: | --- | --- | ---: | ---: |
| selection | all | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 1752 | 0.00% | `B0` 1、`sharp` 1751 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 480、`MISSING_NATIVE_SHOT_RECORD` 2928、`NO_PRIOR_FIXTURES` 96 | 0 | 0 |
| selection | by_cohort · eng.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 380 | 0.00% | `sharp` 380 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 640、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| selection | by_cohort · esp.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 380 | 0.00% | `sharp` 380 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 640、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| selection | by_cohort · fra.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 306 | 0.00% | `sharp` 306 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 90、`MISSING_NATIVE_SHOT_RECORD` 504、`NO_PRIOR_FIXTURES` 18 | 0 | 0 |
| selection | by_cohort · ger.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 306 | 0.00% | `B0` 1、`sharp` 305 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 90、`MISSING_NATIVE_SHOT_RECORD` 504、`NO_PRIOR_FIXTURES` 18 | 0 | 0 |
| selection | by_cohort · ita.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 380 | 0.00% | `sharp` 380 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 640、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| selection | by_active_sides · 0 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 1752 | 0.00% | `B0` 1、`sharp` 1751 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 480、`MISSING_NATIVE_SHOT_RECORD` 2928、`NO_PRIOR_FIXTURES` 96 | 0 | 0 |
| selection | by_active_sides · 1 | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| selection | by_active_sides · 2 | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| selection | by_active_sides · any | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| supplementary | all | `EVALUATED` | 409 / 1826 | 22.40% | `goals` 1417 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 490、`INCOMPLETE_NATIVE_SHOT_RECORD` 2144、`MISSING_NATIVE_SHOT_RECORD` 486、`NO_PRIOR_FIXTURES` 98 | 0 | 0 |
| supplementary | by_cohort · eng.1 | `EVALUATED` | 124 / 380 | 32.63% | `goals` 256 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`INCOMPLETE_NATIVE_SHOT_RECORD` 507、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| supplementary | by_cohort · esp.1 | `EVALUATED` | 97 / 380 | 25.53% | `goals` 283 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`INCOMPLETE_NATIVE_SHOT_RECORD` 534、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| supplementary | by_cohort · fra.1 | `EVALUATED` | 79 / 380 | 20.79% | `goals` 301 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`INCOMPLETE_NATIVE_SHOT_RECORD` 543、`MISSING_NATIVE_SHOT_RECORD` 13、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| supplementary | by_cohort · ger.1 | `EVALUATED` | 12 / 306 | 3.92% | `goals` 294 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 90、`INCOMPLETE_NATIVE_SHOT_RECORD` 19、`MISSING_NATIVE_SHOT_RECORD` 473、`NO_PRIOR_FIXTURES` 18 | 0 | 0 |
| supplementary | by_cohort · ita.1 | `EVALUATED` | 97 / 380 | 25.53% | `goals` 283 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`INCOMPLETE_NATIVE_SHOT_RECORD` 541、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| supplementary | by_active_sides · 0 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 1417 | 0.00% | `goals` 1417 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 490、`INCOMPLETE_NATIVE_SHOT_RECORD` 1773、`MISSING_NATIVE_SHOT_RECORD` 473、`NO_PRIOR_FIXTURES` 98 | 0 | 0 |
| supplementary | by_active_sides · 1 | `EVALUATED` | 384 / 384 | 100.00% | — | `INCOMPLETE_NATIVE_SHOT_RECORD` 371、`MISSING_NATIVE_SHOT_RECORD` 13 | 0 | 0 |
| supplementary | by_active_sides · 2 | `EVALUATED` | 25 / 25 | 100.00% | — | — | 0 | 0 |
| supplementary | by_active_sides · any | `EVALUATED` | 409 / 409 | 100.00% | — | `INCOMPLETE_NATIVE_SHOT_RECORD` 371、`MISSING_NATIVE_SHOT_RECORD` 13 | 0 | 0 |
| supplementary | aggregate_2_5 | `EVALUATED` | 409 / 1826 | 22.40% | `goals` 1417 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 490、`INCOMPLETE_NATIVE_SHOT_RECORD` 2144、`MISSING_NATIVE_SHOT_RECORD` 486、`NO_PRIOR_FIXTURES` 98 | 0 | 0 |
| 2025-26 | all | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 1752 | 0.00% | `sharp` 1752 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 480、`MISSING_NATIVE_SHOT_RECORD` 2928、`NO_PRIOR_FIXTURES` 96 | 0 | 0 |
| 2025-26 | by_cohort · eng.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 380 | 0.00% | `sharp` 380 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 640、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| 2025-26 | by_cohort · esp.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 380 | 0.00% | `sharp` 380 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 640、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| 2025-26 | by_cohort · fra.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 306 | 0.00% | `sharp` 306 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 90、`MISSING_NATIVE_SHOT_RECORD` 504、`NO_PRIOR_FIXTURES` 18 | 0 | 0 |
| 2025-26 | by_cohort · ger.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 306 | 0.00% | `sharp` 306 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 90、`MISSING_NATIVE_SHOT_RECORD` 504、`NO_PRIOR_FIXTURES` 18 | 0 | 0 |
| 2025-26 | by_cohort · ita.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 380 | 0.00% | `sharp` 380 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 640、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| 2025-26 | by_active_sides · 0 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 1752 | 0.00% | `sharp` 1752 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 480、`MISSING_NATIVE_SHOT_RECORD` 2928、`NO_PRIOR_FIXTURES` 96 | 0 | 0 |
| 2025-26 | by_active_sides · 1 | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| 2025-26 | by_active_sides · 2 | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| 2025-26 | by_active_sides · any | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| 2026-27 | all | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 500 | 0.00% | `B0` 2、`sharp` 498 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 480、`MISSING_NATIVE_SHOT_RECORD` 424、`NO_PRIOR_FIXTURES` 96 | 0 | 0 |
| 2026-27 | by_cohort · eng.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 100 | 0.00% | `sharp` 100 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 80、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| 2026-27 | by_cohort · esp.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 119 | 0.00% | `B0` 1、`sharp` 118 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 118、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| 2026-27 | by_cohort · fra.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 90 | 0.00% | `sharp` 90 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 90、`MISSING_NATIVE_SHOT_RECORD` 72、`NO_PRIOR_FIXTURES` 18 | 0 | 0 |
| 2026-27 | by_cohort · ger.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 81 | 0.00% | `B0` 1、`sharp` 80 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 90、`MISSING_NATIVE_SHOT_RECORD` 54、`NO_PRIOR_FIXTURES` 18 | 0 | 0 |
| 2026-27 | by_cohort · ita.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 110 | 0.00% | `sharp` 110 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 100、`MISSING_NATIVE_SHOT_RECORD` 100、`NO_PRIOR_FIXTURES` 20 | 0 | 0 |
| 2026-27 | by_active_sides · 0 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 500 | 0.00% | `B0` 2、`sharp` 498 | `FEWER_THAN_SIX_PRIOR_FIXTURES` 480、`MISSING_NATIVE_SHOT_RECORD` 424、`NO_PRIOR_FIXTURES` 96 | 0 | 0 |
| 2026-27 | by_active_sides · 1 | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| 2026-27 | by_active_sides · 2 | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| 2026-27 | by_active_sides · any | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| certified_archive | all | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 86 | 0.00% | `sharp` 86 | `MISSING_NATIVE_SHOT_RECORD` 90 | 82 | 41 |
| certified_archive | by_cohort · aus.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 4 | 0.00% | `sharp` 4 | — | 8 | 4 |
| certified_archive | by_cohort · bra.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 8 | 0.00% | `sharp` 8 | — | 16 | 8 |
| certified_archive | by_cohort · eng.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 9 | 0.00% | `sharp` 9 | `MISSING_NATIVE_SHOT_RECORD` 18 | 0 | 0 |
| certified_archive | by_cohort · esp.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 9 | 0.00% | `sharp` 9 | `MISSING_NATIVE_SHOT_RECORD` 18 | 0 | 0 |
| certified_archive | by_cohort · fra.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 9 | 0.00% | `sharp` 9 | `MISSING_NATIVE_SHOT_RECORD` 18 | 0 | 0 |
| certified_archive | by_cohort · ger.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 9 | 0.00% | `sharp` 9 | `MISSING_NATIVE_SHOT_RECORD` 18 | 0 | 0 |
| certified_archive | by_cohort · ita.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 9 | 0.00% | `sharp` 9 | `MISSING_NATIVE_SHOT_RECORD` 18 | 0 | 0 |
| certified_archive | by_cohort · jpn.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 4 | 0.00% | `sharp` 4 | — | 8 | 4 |
| certified_archive | by_cohort · kor.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 2 | 0.00% | `sharp` 2 | — | 4 | 2 |
| certified_archive | by_cohort · ned.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 9 | 0.00% | `sharp` 9 | — | 18 | 9 |
| certified_archive | by_cohort · nor.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 8 | 0.00% | `sharp` 8 | — | 16 | 8 |
| certified_archive | by_cohort · swe.1 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 6 | 0.00% | `sharp` 6 | — | 12 | 6 |
| certified_archive | by_active_sides · 0 | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 86 | 0.00% | `sharp` 86 | `MISSING_NATIVE_SHOT_RECORD` 90 | 82 | 41 |
| certified_archive | by_active_sides · 1 | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| certified_archive | by_active_sides · 2 | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| certified_archive | by_active_sides · any | `NOT_EVALUATED_EMPTY_POPULATION` | 0 / 0 | — | — | — | 0 | 0 |
| certified_archive | subsets · big_five | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 45 | 0.00% | `sharp` 45 | `MISSING_NATIVE_SHOT_RECORD` 90 | 0 | 0 |
| certified_archive | subsets · quarter_lines | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 47 | 0.00% | `sharp` 47 | `MISSING_NATIVE_SHOT_RECORD` 50 | 44 | 22 |
| certified_archive | subsets · big_five_quarter_lines | `REJECTED_NO_FEATURE_TRIGGER` | 0 / 25 | 0.00% | `sharp` 25 | `MISSING_NATIVE_SHOT_RECORD` 50 | 0 | 0 |

## 同场配对

改对、改错和净增基于两轨均可结算的比赛。95% 区间按完整比赛日期整组重采样，单位为百分点。

| 样本 | 对照 | 第一比分 | 展示三比分 | 胜平负 | 实盘大小球 |
| --- | --- | --- | --- | --- | --- |
| supplementary | sum − B0 | 0 场 | 0 场 | 0 场 | 0 场 |
| supplementary | sum − sharp | 0 场 | 0 场 | 0 场 | 0 场 |
| supplementary | pos − sum | 改对 1，改错 0，净 +1/1826，+0.1 个百分点，95% [+0.0, +0.2] | 改对 3，改错 2，净 +1/1826，+0.1 个百分点，95% [-0.2, +0.3] | 改对 0，改错 1，净 -1/1826，-0.1 个百分点，95% [-0.2, +0.0] | 0 场 |
| supplementary | pos − B0 | 0 场 | 0 场 | 0 场 | 0 场 |
| supplementary | pos − sharp | 0 场 | 0 场 | 0 场 | 0 场 |

## 射门覆盖分组与联赛

| 样本 | 活跃球队数或联赛 | 计划 | 首选 POS − SUM | 三比分 POS − SUM | 主队均值变化 | 客队均值变化 |
| --- | --- | ---: | --- | --- | --- | --- |
| supplementary | 1 | 384 | 改对 0，改错 0，净 +0/384，+0.0 个百分点，95% [+0.0, +0.0] | 改对 3，改错 1，净 +2/384，+0.5 个百分点，95% [-0.5, +1.6] | -0.0103 (384 场) | -0.0081 (384 场) |
| supplementary | 2 | 25 | 改对 1，改错 0，净 +1/25，+4.0 个百分点，95% [+0.0, +12.0] | 改对 0，改错 1，净 -1/25，-4.0 个百分点，95% [-12.0, +0.0] | -0.0239 (25 场) | -0.0158 (25 场) |
| supplementary | any | 409 | 改对 1，改错 0，净 +1/409，+0.2 个百分点，95% [+0.0, +0.8] | 改对 3，改错 2，净 +1/409，+0.2 个百分点，95% [-0.8, +1.4] | -0.0111 (409 场) | -0.0085 (409 场) |
| supplementary | eng.1 | 380 | 改对 1，改错 0，净 +1/380，+0.3 个百分点，95% [+0.0, +0.9] | 改对 0，改错 0，净 +0/380，+0.0 个百分点，95% [+0.0, +0.0] | -0.0033 (380 场) | -0.0025 (380 场) |
| supplementary | esp.1 | 380 | 改对 0，改错 0，净 +0/380，+0.0 个百分点，95% [+0.0, +0.0] | 改对 0，改错 0，净 +0/380，+0.0 个百分点，95% [+0.0, +0.0] | -0.0033 (380 场) | -0.0022 (380 场) |
| supplementary | fra.1 | 380 | 改对 0，改错 0，净 +0/380，+0.0 个百分点，95% [+0.0, +0.0] | 改对 1，改错 1，净 +0/380，+0.0 个百分点，95% [-0.8, +0.8] | -0.0024 (380 场) | -0.0021 (380 场) |
| supplementary | ger.1 | 306 | 改对 0，改错 0，净 +0/306，+0.0 个百分点，95% [+0.0, +0.0] | 改对 0，改错 1，净 -1/306，-0.3 个百分点，95% [-1.1, +0.0] | -0.0005 (306 场) | -0.0004 (306 场) |
| supplementary | ita.1 | 380 | 改对 0，改错 0，净 +0/380，+0.0 个百分点，95% [+0.0, +0.0] | 改对 2，改错 0，净 +2/380，+0.5 个百分点，95% [+0.0, +1.4] | -0.0026 (380 场) | -0.0022 (380 场) |

## 补充样本 2.5 球均价

1826/1826 场有来源支持的两侧均价。此项单独列示。

| 轨道 | 全赢 / 有效样本 |
| --- | --- |
| sum | 992/1826 (54.3%) |
| pos | 990/1826 (54.2%) |

同场 POS − SUM，改对 3，改错 5，净 -2/1826，-0.1 个百分点，95% [-0.4, +0.2]。

完整覆盖、大小球五类结算及分组结果见 `results.json`。
