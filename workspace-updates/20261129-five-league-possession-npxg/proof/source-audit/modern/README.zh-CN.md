# 现代控球序列数据核验

北京时间 2026 年 11 月 29 日。新增公开来源在五大联赛标准窗口中提供 **0 场**具备完整球队控球段、逐脚 xG 和来源可用时间的可用输入。StatsBomb Open Data 的独立样本由另一条研究轨验证。此处只用历史归档和公开源结构，四场待赛目标只读取原始赛程和截止。

| 实测来源 | 覆盖和字段 | 控球序列证据 |
| --- | --- | --- |
| Understat 归档 | 2020–26 起始年五联赛 35 份 GetLeagueData，共 12,486 条赛程汇总，其中标记完场 11,031 条。包含球队、球员与比赛汇总 xG，归档观察时间可验。 | 汇总响应没有射门行。五个五联赛单场网页返回同一份维护页，HTTP 200，SHA256 5b30fb40930f2528f80af2978f919b833751e5ae74a6cfbd3289502df5fe1ea3。 |
| FotMob 归档 | 86 场时点样本对应 84 份原始详情，五联赛各 9 场。45 场共 1,299 脚，1,295 脚有数值 xG，1,299 脚的团队 ID 可对回赛程。shotmap.shots[] 提供 id、teamId、expectedGoals、situation、period、min、minAdded，17 脚带 Penalty。 | 脚级 ID 与控球段无映射。matchFacts.events.events 记录选定事件，球队控球率及传球网也属于汇总。 |
| ESPN 归档及公开 Commentary | 84 个原始详情覆盖五联赛 45 场。1,259 条 keyEvents 提供时点、球队和部分坐标，5,219 条 commentary 提供 sequence/time/text。公开 Commentary 验出 __espnfitt__，该网页没有 gamepackageJSON 或 expectedGoals 字段。 | commentary.sequence 是评论排列。截至本次对应原始事件中逐脚 xG 与球队控球段覆盖均为零。 |
| IDSSE | DFL 授权 CC BY 4.0。2025-02-02 发布，2022/23 德甲两场、德乙五场。已核两场德甲的四个身份/事件 XML。42 脚都有源 xG、球队 ID、独立 EventId 和 EventTime。 | 42/42 脚及 1,712/1,712 个 Play 的 BallPossessionPhase 等于其本事件编号尾号。两场各有一脚 AssistAction=shot，关联值给的是球员 ID。39/42 脚有 CalculatedFrame，缺失包括两脚未标点球。另供跟踪 XML 的控球方与球是否活跃按帧标注。论文强调直接时钟对齐存在人工标注误差，并报告算法校正最大 27.34 秒。此处保留实际 XML，跟踪流和任何近时点配对未纳入。 |
| Wyscout Pappalardo 等 | Figshare 原版 2017/18 五联赛事件有 eventSec、matchPeriod 及球队、球员、子事件、空间与标签字段。 | 无原生 xG 或球队控球序列字段。 |
| DataHub、Stats Perform、FBref、SkillCorner | DataHub 五联赛索引声明文件来自 Football-Data.co.uk。Stats Perform 托管 Opta 产品说明。FBref 公共请求 403。SkillCorner 官方开放包为 2024/25 澳超 10 场。 | 没有获得可用的现代五联赛原始 Opta/FBref xG 加球队控球段。FBref 访问结果只限本次请求。 |

[保留原文结构审计](archived-source-schema-audit.json) · [逐个 ESPN/FotMob 响应 URI、观察时间和 SHA](archived-source-observations.jsonl) · [公开网页响应核验](public-probe-receipts.json) · [产品及文档核验](documentation-receipts.json) · [IDSSE 原文身份、字段及哈希](idsse-native-boundary-audit.json) · [DFL 授权论文](https://doi.org/10.1038/s41597-025-04505-y) · [IDSSE 数据 v1](https://doi.org/10.6084/m9.figshare.28196177.v1) · [Wyscout 数据原版](https://doi.org/10.6084/m9.figshare.7770599.v1)

四场原登记截止为北京时间 11 月 29 日 22:01:52。八支球队各有一场在截止前已经留存的 FotMob 射门地图，均出自较早的复盘档案，未核至每队完整近期窗口。莱切、亚特兰大、卡利亚里、AC 米兰、西班牙人、赫塔费的 Understat 汇总能核到 10 月上旬。考文垂和伊普斯维奇在这份 10 月采集的旧汇总里缺可核队列。四场的合格控球链覆盖为 0/4。 [赛事及各队溯源](archived-source-schema-audit.json)
