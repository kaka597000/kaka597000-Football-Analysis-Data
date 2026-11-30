# 第一阶段联合比分核的锁定评估与验收

2026 年 11 月 30 日北京时间 13:52:56 锁定，13:56:29 生成一次评估。候选在 2025/26 的 1,752 场三选比 D1 少中 32 场，日聚类 95% 区间为 −3.26 至 −0.36 个百分点。各留出窗的全量四项均未达到第一阶段目标。全部比赛、原始发布覆盖、整盘走水与当天凑不齐三场的日期都保留在各自登记分母中。

- [源码报告、建模取舍和前瞻接口](https://github.com/kaka597000/Football-Analysis/pull/137)
- [五个窗口的全量、分层、精选三场及配对区间](全部窗口统计.md)
- [逐场预测、实际回退、日榜名单和单次结算回执](assessment/731f2d5a2000c414a99c2af15489fa657eae16f79b99a0ba5eb121e978f7bf11)
- [验收及原始运行日志](verification/验收回执.json) · [独立复核的 250,163 项确定性检查](verification/recalc-receipt.json)
- [六个原文件与刷新 CSV 的仓库检索](verification/original-asset-recovery.json) · [匿名 Git 对象的补充结构检查](verification/original-asset-anonymous-blobs.json)
- [五份官方 CSV 归档及抓取时间](refresh_20261129/source-receipts.json) · [500 场身份校验](refresh_20261129/identity-verification.json) · [新增 48 与 86 场认证样本的事件 ID 交集](verification/increment-certified-overlap.json)

参数与显示规则已在打开评价数据前单独推送到源码仓。公开的旧研究已评价过同一历史人群。普通收盘数据只有比赛日期代理，认证的 86 场使用同一机构的原始双市场真实报价时点。五份刷新 CSV 由此次锁参后重新获取，按 11 月 23 日截取。新增 48 场相对先前的 500 场均为新身份，其中 45 场也在认证集中。

## 复核

源码检出本轮 PR，配对数据仓检出本次分支。Python 3.12 使用源码仓现有 requirements.txt 与 requirements-test.txt。把 WCPP_PHASE1_DATA 设为配对数据仓根目录，WCPP_PHASE1_SPLITS 设为本目录的 splits，WCPP_PHASE1_DEVELOPMENT 设为本目录的 development，WCPP_PHASE1_EVIDENCE 设为本目录的 assessment，WCPP_PHASE1_REFRESH 设为本目录的 refresh_20261129。以下命令在源码仓执行。Windows 可把临时文件名替换为系统临时目录的绝对路径。

```bash
python -m unittest -v runtime/research_program/test_kpi_feature_pipeline.py runtime/research_program/test_kpi_marginal_models.py runtime/research_program/test_kpi_score_kernel_v2.py runtime/research_program/test_kpi_selective_ranker.py
WCPP_E2E_REQUIRE_CANDIDATE=1 python -m unittest -v runtime/research_program/test_e2e_phase1_kpi.py
python scripts/run_e2e_phase1_kpi.py --candidate kpi_score_kernel_v2 --splits select,known_holdout,final,certified --draws 5000 --out /tmp/phase1.json --md-out /tmp/phase1.md
python scripts/run_tests.py --layer portable
python scripts/check_repository.py
python -B -m scripts.check_module_portfolio
```

另有逐日重建与原始字节验证。要重复拟合，可在源码仓运行 `python scripts/eval_phase1_kpi.py --fit-lock --lock /tmp/separate-phase1-lock.json`。拟合入口仅读取分开的 fit、selection 和训练赛季的 CSV。新拟合时刻会产生新的锁摘要。要复核已签发的原始统计，可以在本数据目录用以下命令，Python 独立结算器只读取封存轨迹和名单。

```bash
lock_id=731f2d5a2000c414a99c2af15489fa657eae16f79b99a0ba5eb121e978f7bf11
sha256sum --quiet -c SHA256SUMS
python verification/recheck_scorecard.py --scorecard "assessment/$lock_id/single-evaluation.json" --forecasts-dir "assessment/$lock_id" --out /tmp/phase1-independent-check.json
```
