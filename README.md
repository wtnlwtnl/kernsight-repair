# KernSight-Repair

面向系统性能故障的变点检测、根因定位和受限修复实验。保留 [KernSight-RCA Agent](UPSTREAM.md) 的五阶段基线。新路径只从已到达的指标计算证据，单独评估干预效果。

- [评测协议](docs/protocol.md) 固定了主机划分、跨应用测试、首告警计分和修复验证方式。
- [原始代码入口](run_kernsight_rca.py) 保留 `--stage all` 的五阶段流程。
- [数据恢复](scripts/fetch_data.py) 使用 GitLab 历史版本的 AMTrace 和 RCAEval 作者发布的指标，下载后核对 SHA-256。原始数据不进仓库。

在 Python 3.12 虚拟环境中执行

```bash
python -m pip install -e '.[test]'
python -m kernsight repair --out runs/demo
python scripts/fetch_data.py both
python scripts/fetch_data.py both --verify-only
```

AMTrace 使用指标规则生成的弱标签。RCAEval 的注入记录可以评估定位，但两者都没有真实修复结果。修复结论需要独立运行实验。未经确认原始代码发布许可前，请保持本仓库私有。

## 实验入口

在仓库根目录运行。原有的五模块流程与研究路径相互独立。

```bash
python run_kernsight_rca.py --research amtrace
python -m kernsight ablation
python -m kernsight rcaeval
python -m kernsight shift
python -m kernsight repair --repeats 30 --out runs/replay-1
python -m kernsight repair --repeats 30 --seed 77213 --out runs/replay-2
python -m pytest
```

[计分审计](results/legacy.json) · [AMTrace 主结果](results/amtrace.json) · [跨应用结果](results/rcaeval.json) · [探索性校准](results/shift.json) · [受限修复验证](docs/trials.md)
