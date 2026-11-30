# 五大联赛训练档案的 xG 连接核验

2019/20–2023/24 的 8,955 场训练赛程中，7,222 场连接到 Understat 含点球的赛后 xG（80.65%）。1,733 场缺项由 2019/20 的 1,725 场整季未归档和后四季的 8 场源日期冲突组成。后四季实际连接 7,222/7,230（99.89%）。脚本逐条核对两版历史档案的 12,959 行与来源 CSV、Understat 原始比赛 JSON、标准化过程行及已归档连接值。 [历史源归档](../../20261123-kpi-optimization/source-assets.tar.gz) · [复跑结果](archive-join-audit.json)

## 按赛季与联赛统计缺项

| 赛季 | 英超 | 西甲 | 法甲 | 德甲 | 意甲 | 匹配 / 赛程 | 缺项原因 |
|---|---:|---:|---:|---:|---:|---:|---|
| 2019/20 | 380 | 380 | 279 | 306 | 380 | 0 / 1,725 | 五个联赛没有该季 Understat 归档 |
| 2020/21 | 0 | 0 | 0 | 0 | 0 | 1,826 / 1,826 | 全部匹配 |
| 2021/22 | 0 | 1 | 1 | 0 | 0 | 1,824 / 1,826 | 两场日期冲突 |
| 2022/23 | 0 | 0 | 1 | 0 | 0 | 1,825 / 1,826 | 一场日期冲突 |
| 2023/24 | 0 | 1 | 2 | 0 | 2 | 1,747 / 1,752 | 五场日期冲突 |
| 合计 | 380 | 382 | 283 | 306 | 382 | 7,222 / 8,955 | 1,733 场缺项 |

按连接前的归档行序，前五个未连接键如下。五场都缺同联赛同赛季的 Understat 源归档，Football-Data 赛果完整。 [含源 CSV 行与哈希的明细](archive-join-audit.json)

| 联赛、赛季、比赛日期、主队、客队 | CSV 行 | 终场比分 |
|---|---|---:|
| `eng.1, 1920, 2019-08-09, Liverpool, Norwich` | `1920_E0.csv:2` | 4-1 |
| `fra.1, 1920, 2019-08-09, Monaco, Lyon` | `1920_F1.csv:2` | 0-3 |
| `eng.1, 1920, 2019-08-10, Bournemouth, Sheffield United` | `1920_E0.csv:4` | 1-1 |
| `eng.1, 1920, 2019-08-10, Burnley, Southampton` | `1920_E0.csv:5` | 3-0 |
| `eng.1, 1920, 2019-08-10, Crystal Palace, Everton` | `1920_E0.csv:6` | 0-0 |

## 连接键与日期冲突

原归档的 `scripts/join_xg.py` 用联赛、赛季、显式别名转换后的有序主客队建立唯一键，随后要求两源公示日期和终场比分相符。7,222 个接收场次里 3,034 场使用了至少一个显式别名。35 个 Understat 联赛赛季原始归档内，球队展示名、完场比赛 ID 及联赛赛季有序主客队键均通过唯一性检查。8 个日期例外均找到唯一 Understat 比赛 ID，主客和终场比分一致。`Espanol → Espanyol` 和 `Ath Bilbao → Athletic Club` 已实际命中候选。 [复跑结果](archive-join-audit.json) · [原脚本所在归档](../../20261123-kpi-optimization/source-assets.tar.gz)

| 联赛与主客队 | Football-Data 源日期 | Understat 源日期及 ID | 比分 | ESPN 记录时间，北京时间 |
|---|---|---|---:|---|
| 法甲 Lyon–Marseille | 2022-02-01 | 2022-02-02 · `17955` | 2-1 | 2022-02-02 04:00 |
| 西甲 Espanol–Valencia | 2022-05-14 | 2022-05-15 · `17503` | 1-1 | 2022-05-15 00:30 |
| 法甲 Strasbourg–Lyon | 2023-04-28 | 2023-04-30 · `19973` | 1-2 | 2023-04-29 03:00 |
| 法甲 Nice–Lille | 2023-08-11 | 2023-08-12 · `23377` | 1-1 | 2023-08-12 03:00 |
| 法甲 Brest–Lens | 2023-08-13 | 2023-08-12 · `23378` | 3-2 | 2023-08-13 19:00 |
| 西甲 Granada–Ath Bilbao | 2023-12-11 | 2023-12-12 · `22842` | 1-1 | 2023-12-12 04:00 |
| 意甲 Udinese–Roma | 2024-04-25 | 2024-04-14 · `22621` | 1-2 | 2024-04-26 02:00 |
| 意甲 Cagliari–Fiorentina | 2024-05-23 | 2024-05-24 · `22676` | 2-3 | 2024-05-24 02:45 |

ESPN 原始赛程的 8 个事件在主客队、完场比分、比赛时间三项上均与 Football-Data 一致。Football-Data 的 8,955 个开球时钟按 `Europe/London` 转 UTC 后，跨日 0 场，转北京时间后跨日 4,866 场。Understat 的 `datetime` 缺时区后缀，7,070/7,222 个已接收场次的裸时钟与 Football-Data 换算 UTC 后相同。8 个日期例外将两边时钟也一并比较，差值绝对值为 17–266 小时。现有证据支持逐场保留源日期和核验日期，统一改时区无法重现这八场。 [ESPN 原始 JSON 回执](independent-source-checks.json) · [原始响应归档](independent-source-bytes.tar.gz)

Granada–Athletic 在 12 月 10 日源比赛日踢到第 17 分钟后中止，ESPN 将完场事件记在 12 月 11 日源比赛日。Udinese–Roma 于 4 月 14 日开球，俱乐部公告确认余下时间于 4 月 25 日续赛。补充研究若接收这 8 场，可使用已验证的 Football-Data 与 Understat 比赛 ID 对照，保留两边原始日期并单列完成日期。两场中止赛的整场 xG 应自续赛完场后进入后续日期的历史。现有 1,733 项仍标为缺项，8 场验证通过后单独产出研究版本时最多覆盖 7,230/8,955。 [Granada 中止](https://www.theguardian.com/football/2023/dec/10/european-roundup-granada-and-bilbao-game-abandoned-after-fan-tragedy-barcelona-girona-atletico-leverkusen) · [Granada 完场](https://www.espn.com/soccer/match/_/gameId/674166/athletic-club-granada) · [Udinese 续赛公告](https://www.udinese.it/news/squad/date-confirmed-for-resumption-of-udinese-v-roma)

原抓取从赛季起始年 2020 开始，归档有 2020–2026 年五联赛的 35 份原始响应。北京时间 11 月 30 日复查五个 2019 年同源 `getLeagueData` 入口时，全部收到 HTTP 200、26,719 字节的 HTML，页面显示 `We will come back soon`。2019 英超联赛网页和已有历史归档的 2020 英超 JSON 入口返回同一页面，正文 SHA-256 为 `5b30fb40930f2528f80af2978f919b833751e5ae74a6cfbd3289502df5fe1ea3`。待同源正常返回或取得可验的原始归档后，可追加 2019/20 并逐场重跑同一身份、日期和比分核验。 [端点、时点与响应哈希](independent-source-checks.json)

## 原始字段与实际训练输入

Football-Data 由 `raw/close/<season>_<division>.csv` 提供 `Div, Date, Time, HomeTeam, AwayTeam, FTHG, FTAG, FTR`，覆盖从 2019-08-09 到 2024-06-02 的训练赛程。25 个拟合 CSV 的 `HxG/AxG` 列均缺，单独使用 Football-Data 时，该拟合段 xG 标签数为 0。Understat 的 `raw/understat/<league>/<year>/league-data.json` 提供 `dates[].xG.h/a`，标准化的 `rows.jsonl` 保存 `home_xg/away_xg`、反向 xGA 和来源信息。两端逐条核对后绑定到 `xg_understat.home/away`。 [原始源列、日期和哈希](archive-join-audit.json) · [Football-Data 字段表](../../20261123-score-gap-repair/sources/blind-football-data-notes.txt)

Lorient–Strasbourg（Understat `13980`）的 `dates[].xG` 为 `3.07214 / 0.326826`，原始球队记录 `teams[179].history[]` 主侧 `npxG` 为 `2.31211`，客侧 `teams[225].history[]` 为 `0.326826`。`xg_understat.home` 保存的实际值为 `3.07214`。该例原始 JSON SHA-256 为 `73fcb50c98b15f29117bb0044b098a41af8c49d72f48e60dd714ef2736f05e3e`。2,005 个接收场次至少一侧的 xG 与 npxG 相差超过 `1e-5`。 [原始 JSON 片段与字段对照](archive-join-audit.json)

| 度量 | 主队最小 / 最大 | 客队最小 / 最大 |
|---|---:|---:|
| 原训练连接字段 xG | 0 / 6.88189 | 0 / 6.49734 |
| 原生球队历史 npxG | 0 / 6.88189 | 0 / 5.18503 |

接收的 Understat 原日期范围为 2020-08-21 至 2024-06-02，归档观测为北京时间 2026-10-15 09:16:48–09:17:38，首知及来源发布时间均空。`normalized/closing-proxy-with-xg.jsonl.gz` 解压 SHA-256 为 `dcde0eeb455938222ffba6c18899c74d224963c0656a8fa8ac531230d341c63d`，与 `training-xg/artifact.json` 的 `source_data_sha256` 相同。训练样本保留全部 8,955 场，以真实进球为标签。当天预测输入生成完才把当天赛后 xG 加入球队近六场历史，下个比赛日据此生成 `own_xgf/xga/xg_n` 和对手对应字段。数据进入独立 KPI `form_xg` 以及比例为 25%/50% 的融合臂，先验缺项按近期进球收缩。该研究的选型结果为 `market`。二轮排名研究同样从只含更早日期的近况队列读取该连接。 [KPI 训练入口](https://github.com/kaka597000/Football-Analysis/blob/52450012497bc43da4f13a4228b17a3f27b27a67/scripts/train_kpi_candidate.py#L30-L60) · [训练归档](../../20261123-kpi-optimization/candidate-and-forward.tar.gz) · [二轮结果](../../20261123-kpi-ranking/modern-summary.json)

## 原生球队 npxG 补充数据

补充文件按原 Understat 球队 ID、原始比赛时钟、主客侧精确定位双方球队历史，逐场验证球队 xG 与比赛 xG 同值，以及 `npxGA` 与对手 `npxG` 同值。8,955 行逐一保留原 Football-Data match ID，7,222 行双侧包含 xG/xGA、npxG/npxGA、Understat 比赛和球队 ID、来源 SHA-256、原观察时点及首知空值。1,733 场缺项保持空值，主队 2 个、客队 5 个真实的零 npxG 保留为数字零。该资料粒度为整场球队赛后汇总。它可供之后赛事的近期先验研究，历史时点认证仍取决于可验证的来源发布时间。 [球队补充 JSONL](understat-team-xg-npxg.jsonl.gz) · [字段、校验和极值比赛见证](archive-join-audit.json)

## 本地复跑

在当前目录运行以下命令。脚本使用 Python 3.10 及以上版本的标准库，检查归档源和后续独立响应的校验和，重建可选的压缩球队面板并在标准输出写出核验 JSON。 [核验脚本](replay_archive_join.py)

```bash
python replay_archive_join.py --emit-team-npxg understat-team-xg-npxg.jsonl.gz > archive-join-audit.json
```
