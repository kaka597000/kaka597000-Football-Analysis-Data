# StatsBomb Open Data 控球序列输入审计

数据来源为 StatsBomb Open Data，锁定 Git 提交 `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`。逐文件核验了 27 份五大联赛赛季目录及 2,169 份男子常规联赛事件数组。事件数组字节数和 Git blob 校验值均匹配固定目录树。事件文件总计 6,678,330,107 字节，按来源 URL 排序的校验清单承诺值为 `d34a1f0af03aa896b39dbd3fbf49d81f07178856c98a2af7a0b8c3617cf94404`。[StatsBomb 固定版本](https://github.com/statsbomb/open-data/tree/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb) · [重建清单](reconstruction-manifest.json)

StatsBomb 用户协议允许公开分享非商业分析，出版物须注明 StatsBomb 并使用其官方品牌标志。制作公开图表或报告时，请从官方媒体包取得相应标志并与数据来源署名一同展示。官方链接已实测可达并跳转到 Hudl 品牌库。本目录保存来源链接、校验值和汇总分析。原始事件、逐场模型输入及逐射门原语保存在本地研究工作区。[用户协议](https://github.com/statsbomb/open-data/blob/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb/LICENSE.pdf) · [StatsBomb 官方媒体包](https://statsbomb.com/media-pack/) · [核验后的品牌库](https://hudl.bynder.com/web/3995540F-A52E-4EB3-855B7726FCBC2983?viewType=grid)

## 规则与覆盖

逐场读取单一事件数组，核对两队身份、连续事件序号、唯一事件 ID、两段半场边界和 90 分钟归档赛果。保留 StatsBomb 第 1、2 节的射门。点球 xG 独立汇总供两种口径共用。乌龙球事件不计入射门 xG，点球之后同一原生控球内的非点球射门仍计入。以射门队和原生控球 ID 为分组键，每组计算 \(1-\prod_i(1-q_i)\)。归档比赛日沿用来源的比赛日期。没有获证的逐场公开首次可知时间，全部按历史日期代理处理。[StatsBomb 事件定义](https://github.com/statsbomb/open-data/blob/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb/doc/Open%20Data%20Events%20v4.0.0.pdf)

2,169 场都保留在完整分母，1,596 场的双侧输入可配对。其余 573 场涉及 671 脚射门队与原生控球队不同的非点球射门。只缺主侧 275 场，只缺客侧 255 场，两侧均缺 43 场。23 次原生控球 ID 倒退和 1 次原生节次倒退只记顺序告警。校验后的双侧样本包含 39,037 脚非点球射门、36,044 个含非点球射门的原生控球组、433 脚点球及同组点球后的 31 脚非点球射门。

下列差额为合格比赛两队逐脚非点球 xG 之和减逐控球序列非点球 xG 之和，按场平均。完整赛季明细和保留小数九位的输入差额见机器清单。[重建清单](reconstruction-manifest.json)

| 联赛和赛季 | 目录场次 | 双侧合格 | 平均输入差额 |
|---|---:|---:|---:|
| 英超 2015/16 | 380 | 295 | 0.036863 |
| 西甲 2015/16 | 380 | 280 | 0.037736 |
| 意甲 2015/16 | 380 | 279 | 0.033357 |
| 法甲 2015/16 | 377 | 268 | 0.037687 |
| 德甲 2015/16，勒沃库森赛事 | 34 | 31 | 0.039151 |
| 西甲 2019/20，巴塞罗那赛事 | 33 | 22 | 0.028747 |
| 西甲 2020/21，巴塞罗那赛事 | 35 | 21 | 0.083740 |
| 法甲 2021/22，巴黎圣日耳曼赛事 | 26 | 15 | 0.047932 |
| 法甲 2022/23，巴黎圣日耳曼赛事 | 32 | 22 | 0.074813 |
| 德甲 2023/24，勒沃库森赛事 | 34 | 21 | 0.056986 |
| 全部已审目录，含其他历史赛季 | 2,169 | 1,596 | 0.040012 |

2015/16 共 1,153/1,551 场双侧合格。从 2019/20 起共 101/160 场双侧合格，目录仅覆盖上述三个俱乐部的选定比赛。2024/25、2025/26、2026/27 三季均无五大联赛目录行。

## 本地重建

从配套源码仓根目录使用 Python 3.12。

```bash
python scripts/kpi_possession_statsbomb.py \
  --out-dir /tmp/statsbomb-possession \
  --workers 8
```

重复读取已核验的 `snapshot/` 时，在同一命令加 `--offline`。采用其他缓存目录时传入 `--cache-dir`。公开清单给出目录、许可、事件定义和 27 份赛季元数据的不可变来源 URL 与摘要，以及四份本地 JSONL 的完整 SHA-256。整批离线重建的四份 JSONL 逐字节一致。对本地保留的 54,153 脚原语用十进制独立复算，在 \(10^{-12}\) 内复核每个可用的球队侧两种非点球 xG 及点球 xG。

`matches.jsonl` 每行对应一场目录赛事。`home_available` 和 `away_available` 只表示各自的进攻输入，`paired_usable` 表示双方攻防输入均完整。`*_sum_npxga` 和 `*_pos_npxga` 从对手相应进攻量镜像。已核验的零射门用数值 `0`，缺失侧用 `null` 并保留 `*_unavailable_reasons`。`*_shot_count` 和 `*_possession_count` 分别计非点球射门及至少有一脚非点球射门的原生控球组。点球列为 `*_penalty_xg`、`*_penalty_shots`。

下列缩短示例仅用合成球队和数值展示输入字段。

```json
{
  "source": "statsbomb_open_data",
  "league": "eng.1",
  "season": "1516",
  "source_match_id": "SYNTHETIC_ONLY",
  "game_date": "2015-08-08",
  "home_name": "Synthetic Home",
  "away_name": "Synthetic Away",
  "paired_usable": true,
  "home_available": true,
  "away_available": true,
  "home_sum_npxg": 0.55,
  "away_sum_npxg": 0.40,
  "home_pos_npxg": 0.50,
  "away_pos_npxg": 0.40,
  "home_penalty_xg": 0.50,
  "away_penalty_xg": 0.00,
  "home_penalty_shots": 1,
  "away_penalty_shots": 0,
  "source_first_known_at": null
}
```
