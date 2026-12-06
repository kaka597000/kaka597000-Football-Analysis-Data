# WCPP-SHARP-KERNEL-1 赛后分桶复盘报告

- 生成时间（北京时间）：`2026-12-07T07:38:10.674128+08:00`
- 冻结目录：`2026-12-06-sunday-10leagues`
- 评估口径：`prematch` / `revision_policy=first`（正式 KPI 严格过滤 `formal_kpi_eligible=True`，并列展示全批分母与正式有效分母）

## 1. 总体汇总（双分母并列）

| 指标 | 正式有效分母 (`eligible_settled`) | 正式命中 / 全批完场分母 (`settled_batch / total_batch`) |
| --- | --- | --- |
| 场次构成（全批 / 正式有效 / 非正式研究 / 弃权） | 正式有效 `26/31`（正式覆盖率 83.9%） | 全批 `31`（非正式 `0` / 弃权 `5`） |
| 结算进度（已完场 / 未完场） | 正式有效已完场 `25` | 全批已完场 `30/31`（未完场 `1`） |
| Top1 精确比分命中 | `3/25`（12.0%） | `3/30`（10.0%） |
| Top3 三选命中 | `9/25`（36.0%） | `9/30`（30.0%） |
| 1X2 胜平负命中 | `12/25`（48.0%） | `12/30`（40.0%） |
| 亚盘大小球严格全赢 `win/(total-push)` | `12/24`（50.0%；赢 `12` / 半赢 `0` / 走 `1` / 半输 `2` / 输 `10`） | 全批非走盘 `12/29`（41.4%） |

## 2. 自动分桶统计

### 优先赛事范围 (`in_primary_scope`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `open_scope_other` | `6/6/1` | `1/1` (100.0%) / `1/6` (16.7%) | `1/1` (100.0%) / `1/6` (16.7%) | `0/1` (0.0%) / `0/6` (0.0%) | `1/1` (100.0%) | 33.3% / 0.0% / 100.0% |
| `primary_scope` | `25/24/24` | `2/24` (8.3%) / `2/24` (8.3%) | `8/24` (33.3%) / `8/24` (33.3%) | `12/24` (50.0%) / `12/24` (50.0%) | `11/23` (47.8%) | 54.2% / 25.0% / 40.0% |

### 校准域 (`calibration_domain`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `in_domain_big5` | `16/16/16` | `1/16` (6.2%) / `1/16` (6.2%) | `6/16` (37.5%) / `6/16` (37.5%) | `7/16` (43.8%) / `7/16` (43.8%) | `8/16` (50.0%) | 43.8% / 18.8% / 50.0% |
| `ood_transfer` | `15/14/9` | `2/9` (22.2%) / `2/14` (14.3%) | `3/9` (33.3%) / `3/14` (21.4%) | `5/9` (55.6%) / `5/14` (35.7%) | `4/8` (50.0%) | 57.1% / 21.4% / 40.0% |

### 盘口质量分层 (`market_quality_tier`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `tier1_sharp_consensus` | `26/25/25` | `3/25` (12.0%) / `3/25` (12.0%) | `9/25` (36.0%) / `9/25` (36.0%) | `12/25` (48.0%) / `12/25` (48.0%) | `12/24` (50.0%) | 52.0% / 24.0% / 45.5% |
| `unknown` | `5/5/0` | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) | 40.0% / 0.0% / - |

### 分联赛 (`competition`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `bra.copa_do_brazil` | `1/1/0` | `0/0` (-) / `0/1` (0.0%) | `0/0` (-) / `0/1` (0.0%) | `0/0` (-) / `0/1` (0.0%) | `0/0` (-) | 0.0% / 0.0% / - |
| `eng.1` | `3/3/3` | `1/3` (33.3%) / `1/3` (33.3%) | `1/3` (33.3%) / `1/3` (33.3%) | `0/3` (0.0%) / `0/3` (0.0%) | `1/3` (33.3%) | 33.3% / 0.0% / 100.0% |
| `eng.2` | `1/1/1` | `1/1` (100.0%) / `1/1` (100.0%) | `1/1` (100.0%) / `1/1` (100.0%) | `0/1` (0.0%) / `0/1` (0.0%) | `1/1` (100.0%) | 0.0% / 0.0% / 100.0% |
| `esp.1` | `4/4/4` | `0/4` (0.0%) / `0/4` (0.0%) | `1/4` (25.0%) / `1/4` (25.0%) | `1/4` (25.0%) / `1/4` (25.0%) | `0/4` (0.0%) | 25.0% / 25.0% / 100.0% |
| `fra.1` | `3/3/3` | `0/3` (0.0%) / `0/3` (0.0%) | `2/3` (66.7%) / `2/3` (66.7%) | `3/3` (100.0%) / `3/3` (100.0%) | `2/3` (66.7%) | 33.3% / 0.0% / - |
| `ger.1` | `2/2/2` | `0/2` (0.0%) / `0/2` (0.0%) | `0/2` (0.0%) / `0/2` (0.0%) | `1/2` (50.0%) / `1/2` (50.0%) | `2/2` (100.0%) | 50.0% / 50.0% / 0.0% |
| `ita.1` | `4/4/4` | `0/4` (0.0%) / `0/4` (0.0%) | `2/4` (50.0%) / `2/4` (50.0%) | `2/4` (50.0%) / `2/4` (50.0%) | `3/4` (75.0%) | 75.0% / 25.0% / 0.0% |
| `ned.1` | `4/3/3` | `1/3` (33.3%) / `1/3` (33.3%) | `1/3` (33.3%) / `1/3` (33.3%) | `2/3` (66.7%) / `2/3` (66.7%) | `1/3` (33.3%) | 66.7% / 33.3% / 33.3% |
| `nor.1` | `5/5/5` | `0/5` (0.0%) / `0/5` (0.0%) | `1/5` (20.0%) / `1/5` (20.0%) | `3/5` (60.0%) / `3/5` (60.0%) | `2/4` (50.0%) | 80.0% / 40.0% / 0.0% |
| `por.1` | `4/4/0` | `0/0` (-) / `0/4` (0.0%) | `0/0` (-) / `0/4` (0.0%) | `0/0` (-) / `0/4` (0.0%) | `0/0` (-) | 50.0% / 0.0% / - |

### 大比分/打穿预警 (`high_scoring_alert`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `high` | `6/6/6` | `1/6` (16.7%) / `1/6` (16.7%) | `1/6` (16.7%) / `1/6` (16.7%) | `4/6` (66.7%) / `4/6` (66.7%) | `4/6` (66.7%) | 83.3% / 50.0% / 33.3% |
| `none` | `16/15/15` | `2/15` (13.3%) / `2/15` (13.3%) | `5/15` (33.3%) / `5/15` (33.3%) | `6/15` (40.0%) / `6/15` (40.0%) | `5/14` (35.7%) | 40.0% / 20.0% / 50.0% |
| `unavailable` | `5/5/0` | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) | 40.0% / 0.0% / - |
| `watch` | `4/4/4` | `0/4` (0.0%) / `0/4` (0.0%) | `3/4` (75.0%) / `3/4` (75.0%) | `2/4` (50.0%) / `2/4` (50.0%) | `3/4` (75.0%) | 50.0% / 0.0% / 50.0% |

### 冷门预警 (`upset_alert`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `none` | `26/25/25` | `3/25` (12.0%) / `3/25` (12.0%) | `9/25` (36.0%) / `9/25` (36.0%) | `12/25` (48.0%) / `12/25` (48.0%) | `12/24` (50.0%) | 52.0% / 24.0% / 45.5% |
| `unavailable` | `5/5/0` | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) / `0/5` (0.0%) | `0/0` (-) | 40.0% / 0.0% / - |

## 3. 逐场明细

| 赛事 | 对阵 | KPI资格 | 分层 | 预警(HS/UP) | 展示预测(首选 / Top3 / 1X2 / 大小) | 实测赛果 | 命中(首选/Top3/1X2/大小) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ned.1` | Heerenveen vs SC Cambuur | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-1` / `2-1,1-1,3-1` / `home` / `over 3.5` | `2-1` | `Y/Y/Y/loss` |
| `ita.1` | Genoa vs Torino | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,1-0,0-0` / `home` / `over 2.25` | `2-2` | `N/N/N/win` |
| `eng.2` | Burnley vs Preston North End | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,2-1,1-0` / `home` / `under 2.75` | `1-1` | `Y/Y/N/win` |
| `esp.1` | Osasuna vs Elche | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,1-0,2-1` / `home` / `over 2.25` | `2-0` | `N/N/Y/half_loss` |
| `nor.1` | Sarpsborg FK vs SK Brann | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `1-1` / `1-1,2-1,2-2` / `home` / `over 3.5` | `3-2` | `N/N/Y/win` |
| `ned.1` | Go Ahead Eagles vs FC Twente | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `1-2` / `1-2,1-1,0-2` / `away` / `over 3.25` | `3-2` | `N/N/N/win` |
| `ned.1` | Ajax Amsterdam vs FC Utrecht | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-0` / `2-0,2-1,3-1` / `home` / `under 3.75` | `4-0` | `N/N/Y/half_loss` |
| `ita.1` | Lazio vs Atalanta | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `1-1` / `1-1,2-1,2-2` / `home` / `over 3.25` | `2-2` | `N/Y/N/win` |
| `fra.1` | Troyes vs Lyon | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,0-1,1-2` / `away` / `under 2.5` | `1-2` | `N/Y/Y/loss` |
| `eng.1` | Newcastle United vs Sunderland | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-0` / `1-0,1-1,2-0` / `home` / `under 2.5` | `0-1` | `N/N/N/win` |
| `eng.1` | Everton vs Fulham | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,1-0,2-1` / `home` / `under 2.5` | `2-2` | `N/N/N/loss` |
| `ger.1` | Schalke 04 vs Borussia Dortmund | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,1-2,0-2` / `away` / `under 3.0` | `0-1` | `N/N/Y/win` |
| `esp.1` | Athletic Club vs Real Madrid | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `1-2` / `1-2,1-1,0-2` / `away` / `over 3.25` | `1-1` | `N/Y/N/loss` |
| `por.1` | Rio Ave vs Casa Pia | `abstain` | `unknown` | `unavailable/unavailable` | `-` / `-` / `-` / `-` | `2-2` | `-/-/-/-` |
| `por.1` | Estrela vs Gil Vicente | `abstain` | `unknown` | `unavailable/unavailable` | `-` / `-` / `-` / `-` | `1-0` | `-/-/-/-` |
| `ned.1` | ADO Den Haag vs Excelsior | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,2-1,1-2` / `home` / `under 2.75` | `未结算(POSTPONED)` | `-` |
| `nor.1` | Tromso vs IK Start | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `2-1` / `2-1,1-1,2-0` / `home` / `under 3.0` | `5-0` | `N/N/Y/loss` |
| `nor.1` | Kristiansund BK vs Lillestrom | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `1-1` / `1-1,2-1,1-2` / `home` / `over 3.25` | `4-0` | `N/N/Y/win` |
| `nor.1` | KFUM Oslo vs Fredrikstad | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,1-2,2-1` / `away` / `under 3.0` | `2-1` | `N/Y/N/push` |
| `fra.1` | Stade Rennais vs Brest | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `1-1` / `1-1,2-1,1-2` / `home` / `over 3.0` | `4-3` | `N/N/Y/win` |
| `eng.1` | Tottenham Hotspur vs Arsenal | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,0-1,1-2` / `away` / `over 2.5` | `1-1` | `Y/Y/N/loss` |
| `ger.1` | SV Elversberg vs VfB Stuttgart | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `1-1` / `1-1,1-2,2-2` / `away` / `over 3.5` | `5-2` | `N/N/N/win` |
| `ita.1` | Juventus vs Udinese | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-0` / `1-0,2-0,1-1` / `home` / `under 2.5` | `4-0` | `N/N/Y/loss` |
| `esp.1` | Getafe vs Valencia | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,0-0,1-0` / `home` / `under 2.0` | `0-3` | `N/N/N/loss` |
| `por.1` | Estoril vs Vitória de Guimaraes | `abstain` | `unknown` | `unavailable/unavailable` | `-` / `-` / `-` / `-` | `0-0` | `-/-/-/-` |
| `nor.1` | Hamarkameratene vs Sandefjord | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,2-1,1-2` / `home` / `under 2.75` | `3-3` | `N/N/N/loss` |
| `bra.copa_do_brazil` | Grêmio vs Palmeiras | `abstain` | `unknown` | `unavailable/unavailable` | `-` / `-` / `-` / `-` | `1-2` | `-/-/-/-` |
| `ita.1` | AC Milan vs Parma | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `2-0` / `2-0,3-0,1-0` / `home` / `under 3.0` | `1-0` | `N/Y/Y/win` |
| `fra.1` | Marseille vs Nice | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,2-1,1-0` / `home` / `under 2.75` | `1-0` | `N/Y/Y/win` |
| `esp.1` | Atlético Madrid vs Real Betis | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `2-0` / `2-0,2-1,1-1` / `home` / `under 3.0` | `5-6` | `N/N/N/loss` |
| `por.1` | FC Famalicao vs Académico de Viseu | `abstain` | `unknown` | `unavailable/unavailable` | `-` / `-` / `-` / `-` | `3-1` | `-/-/-/-` |
