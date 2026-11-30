# POS 原生事件前瞻入口核验

`result.json` 记录本次离线观察时间、原始事件与目录摘要、2015/16 正控的窗口、2026/27 四场负控的缺数原因，以及原计划四份首次冻结的重跑结果。旧单在临时副本重跑。JSON 的 UTC 时间以 +00:00 标明，既有首单保留原北京时间 +08:00。赛事年份与本次原始字节读取时间分别记录。负控只测试原生触发，不重建当时的市场报价。

在本目录运行下列命令。复跑的观察时刻反映本次运行，校验脚本会逐值检查原先封存的正控 λ 差和四份首单的完整字节。

```bash
python verify.py \
  --source /workspace/football-xg-audit-source-20261130 \
  --study /workspace/football-xg-audit-data-20261130/workspace-updates/20261129-five-league-possession-npxg \
  --snapshot /workspace/kpi-possession-research-20261129/statsbomb/snapshot \
  --prospective /workspace/kpi-possession-research-20261129/prospective
```

原始事件与比赛目录来自 [StatsBomb Open Data](https://github.com/statsbomb/open-data/tree/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb)。本目录仅保存证明摘要及脚本。
