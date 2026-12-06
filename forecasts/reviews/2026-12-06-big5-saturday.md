# WCPP-SHARP-KERNEL-1 赛后分桶复盘报告

- 生成时间（北京时间）：`2026-12-06T13:01:24.921776+08:00`
- 冻结目录：`local_freezes`
- 评估口径：`prematch` / `revision_policy=first`（正式 KPI 严格过滤 `formal_kpi_eligible=True`，并列展示全批分母与正式有效分母）

## 1. 总体汇总（双分母并列）

| 指标 | 正式有效分母 (`eligible_settled`) | 正式命中 / 全批完场分母 (`settled_batch / total_batch`) |
| --- | --- | --- |
| 场次构成（全批 / 正式有效 / 非正式研究 / 弃权） | 正式有效 `25/25`（正式覆盖率 100.0%） | 全批 `25`（非正式 `0` / 弃权 `0`） |
| 结算进度（已完场 / 未完场） | 正式有效已完场 `24` | 全批已完场 `24/25`（未完场 `1`） |
| Top1 精确比分命中 | `2/24`（8.3%） | `2/24`（8.3%） |
| Top3 三选命中 | `7/24`（29.2%） | `7/24`（29.2%） |
| 1X2 胜平负命中 | `8/24`（33.3%） | `8/24`（33.3%） |
| 亚盘大小球严格全赢 `win/(total-push)` | `5/22`（22.7%；赢 `5` / 半赢 `0` / 走 `2` / 半输 `6` / 输 `11`） | 全批非走盘 `5/22`（22.7%） |

## 2. 自动分桶统计

### 优先赛事范围 (`in_primary_scope`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `primary_scope` | `25/24/24` | `2/24` (8.3%) / `2/24` (8.3%) | `7/24` (29.2%) / `7/24` (29.2%) | `8/24` (33.3%) / `8/24` (33.3%) | `5/22` (22.7%) | 25.0% / 8.3% / 66.7% |

### 校准域 (`calibration_domain`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `in_domain_big5` | `25/24/24` | `2/24` (8.3%) / `2/24` (8.3%) | `7/24` (29.2%) / `7/24` (29.2%) | `8/24` (33.3%) / `8/24` (33.3%) | `5/22` (22.7%) | 25.0% / 8.3% / 66.7% |

### 盘口质量分层 (`market_quality_tier`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `tier1_sharp_consensus` | `25/24/24` | `2/24` (8.3%) / `2/24` (8.3%) | `7/24` (29.2%) / `7/24` (29.2%) | `8/24` (33.3%) / `8/24` (33.3%) | `5/22` (22.7%) | 25.0% / 8.3% / 66.7% |

### 分联赛 (`competition`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `eng.1` | `7/6/6` | `1/6` (16.7%) / `1/6` (16.7%) | `2/6` (33.3%) / `2/6` (33.3%) | `1/6` (16.7%) / `1/6` (16.7%) | `2/5` (40.0%) | 16.7% / 16.7% / 66.7% |
| `esp.1` | `4/4/4` | `0/4` (0.0%) / `0/4` (0.0%) | `2/4` (50.0%) / `2/4` (50.0%) | `3/4` (75.0%) / `3/4` (75.0%) | `1/4` (25.0%) | 50.0% / 25.0% / 0.0% |
| `fra.1` | `5/5/5` | `0/5` (0.0%) / `0/5` (0.0%) | `0/5` (0.0%) / `0/5` (0.0%) | `1/5` (20.0%) / `1/5` (20.0%) | `2/4` (50.0%) | 0.0% / 0.0% / 75.0% |
| `ger.1` | `6/6/6` | `1/6` (16.7%) / `1/6` (16.7%) | `3/6` (50.0%) / `3/6` (50.0%) | `3/6` (50.0%) / `3/6` (50.0%) | `0/6` (0.0%) | 33.3% / 0.0% / 66.7% |
| `ita.1` | `3/3/3` | `0/3` (0.0%) / `0/3` (0.0%) | `0/3` (0.0%) / `0/3` (0.0%) | `0/3` (0.0%) / `0/3` (0.0%) | `0/3` (0.0%) | 33.3% / 0.0% / 100.0% |

### 大比分/打穿预警 (`high_scoring_alert`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `high` | `11/10/10` | `0/10` (0.0%) / `0/10` (0.0%) | `2/10` (20.0%) / `2/10` (20.0%) | `6/10` (60.0%) / `6/10` (60.0%) | `1/9` (11.1%) | 50.0% / 10.0% / 57.1% |
| `none` | `9/9/9` | `0/9` (0.0%) / `0/9` (0.0%) | `2/9` (22.2%) / `2/9` (22.2%) | `2/9` (22.2%) / `2/9` (22.2%) | `4/9` (44.4%) | 11.1% / 0.0% / 66.7% |
| `watch` | `5/5/5` | `2/5` (40.0%) / `2/5` (40.0%) | `3/5` (60.0%) / `3/5` (60.0%) | `0/5` (0.0%) / `0/5` (0.0%) | `0/4` (0.0%) | 0.0% / 20.0% / 100.0% |

### 冷门预警 (`upset_alert`)

| 分桶 | 全批/已完场/正式有效完场 | 首选(有效 / 全批) | Top3(有效 / 全批) | 1X2(有效 / 全批) | 大小球全赢 `win/(n-push)` | 实测4+球 / 净胜3+ / 冷门率 |
| --- | --- | --- | --- | --- | --- | --- |
| `none` | `25/24/24` | `2/24` (8.3%) / `2/24` (8.3%) | `7/24` (29.2%) / `7/24` (29.2%) | `8/24` (33.3%) / `8/24` (33.3%) | `5/22` (22.7%) | 25.0% / 8.3% / 66.7% |

## 3. 逐场明细

| 赛事 | 对阵 | KPI资格 | 分层 | 预警(HS/UP) | 展示预测(首选 / Top3 / 1X2 / 大小) | 实测赛果 | 命中(首选/Top3/1X2/大小) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `eng.1` | Chelsea vs Liverpool | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `1-1` / `1-1,1-2,2-2` / `away` / `over 3.0` | `3-0` | `N/N/N/push` |
| `esp.1` | Racing Santander vs Deportivo | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `1-1` / `1-1,2-1,1-2` / `home` / `over 3.25` | `1-2` | `N/Y/N/half_loss` |
| `ita.1` | Monza vs Como | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `0-2` / `0-2,1-2,1-1` / `away` / `over 3.0` | `2-0` | `N/N/N/loss` |
| `ger.1` | 1. FC Union Berlin vs Hamburg SV | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,2-1,1-0` / `home` / `under 2.75` | `1-2` | `N/N/N/half_loss` |
| `ger.1` | FC Augsburg vs FC Cologne | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `1-1` / `1-1,2-1,2-2` / `home` / `over 3.25` | `2-0` | `N/N/Y/loss` |
| `ger.1` | SC Freiburg vs TSG Hoffenheim | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `1-1` / `1-1,2-1,2-0` / `home` / `over 3.25` | `1-1` | `Y/Y/N/loss` |
| `ger.1` | Bayer Leverkusen vs Borussia Mönchengladbach | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-1` / `2-1,2-0,3-1` / `home` / `under 3.75` | `3-1` | `N/Y/Y/half_loss` |
| `ger.1` | RB Leipzig vs Mainz | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-1` / `2-1,1-1,3-1` / `home` / `under 3.5` | `1-3` | `N/N/N/loss` |
| `eng.1` | Manchester United vs Coventry City | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-1` / `2-1,1-1,2-0` / `home` / `over 3.25` | `未结算(RESULT_FIXTURE_IDENTITY_MISMATCH)` | `-` |
| `eng.1` | Leeds United vs Ipswich Town | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `2-0` / `2-0,1-0,2-1` / `home` / `under 2.75` | `2-1` | `N/Y/Y/half_loss` |
| `eng.1` | Aston Villa vs Crystal Palace | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,2-1,2-0` / `home` / `under 3.0` | `3-3` | `N/N/N/loss` |
| `eng.1` | AFC Bournemouth vs Hull City | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `2-0` / `2-0,1-0,2-1` / `home` / `under 2.75` | `0-2` | `N/N/N/win` |
| `esp.1` | Rayo Vallecano vs Levante | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,2-1,1-0` / `home` / `under 2.75` | `2-1` | `N/Y/Y/half_loss` |
| `fra.1` | Lille vs AJ Auxerre | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `2-0` / `2-0,1-0,2-1` / `home` / `over 2.5` | `1-1` | `N/N/N/loss` |
| `ita.1` | Frosinone vs Internazionale | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `1-2` / `1-2,1-3,1-1` / `away` / `under 4.0` | `4-4` | `N/N/N/loss` |
| `eng.1` | Nottingham Forest vs Brighton & Hove Albion | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,0-1,1-2` / `away` / `under 2.5` | `0-0` | `N/N/N/win` |
| `esp.1` | Villarreal vs Real Sociedad | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `1-1` / `1-1,2-1,2-2` / `home` / `over 3.25` | `3-1` | `N/N/Y/win` |
| `ger.1` | Eintracht Frankfurt vs Werder Bremen | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `1-1` / `1-1,2-1,2-2` / `home` / `over 3.25` | `2-1` | `N/Y/Y/half_loss` |
| `ita.1` | Napoli vs Lecce | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-0` / `2-0,2-1,3-0` / `home` / `over 3.25` | `0-1` | `N/N/N/loss` |
| `fra.1` | Strasbourg vs Lorient | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `1-1` / `1-1,1-0,2-1` / `home` / `under 2.5` | `0-2` | `N/N/N/win` |
| `fra.1` | Paris FC vs Le Mans | `formal_kpi` | `tier1_sharp_consensus` | `none/none` | `2-0` / `2-0,2-1,1-0` / `home` / `under 3.0` | `0-0` | `N/N/N/win` |
| `fra.1` | AS Monaco vs Angers | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-0` / `2-0,3-0,1-0` / `home` / `over 3.0` | `2-1` | `N/N/Y/push` |
| `fra.1` | Lens vs Le Havre AC | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-0` / `2-0,2-1,3-0` / `home` / `over 3.25` | `0-1` | `N/N/N/loss` |
| `eng.1` | Brentford vs Manchester City | `formal_kpi` | `tier1_sharp_consensus` | `watch/none` | `1-1` / `1-1,1-2,2-2` / `away` / `over 3.25` | `1-1` | `Y/Y/N/loss` |
| `esp.1` | Barcelona vs Celta Vigo | `formal_kpi` | `tier1_sharp_consensus` | `high/none` | `2-0` / `2-0,3-0,2-1` / `home` / `under 3.5` | `4-1` | `N/N/Y/loss` |
