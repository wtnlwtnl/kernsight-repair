# 拿自己的数据试跑

请先在仓库根目录执行 `python -m pip install -e .`。这里的两条命令只读输入并输出 JSON，绝不修改生产系统。能在本地应用实例中真正改动配置并复核、撤销的是 `python -m kernsight repair`。

## 1. 无标签检测与根因候选

```bash
python -m kernsight diagnose --csv examples/metrics.csv --fields cpu_ms,query_ms
```

示例是生成的教学数据，时刻 49 起查询耗时变大，时刻 50 发出首告警。文件需有递增的数值时间列 `time`。用 `--fields` 只列原始指标，不要把标签、后验统计、故障类型、主机名或事件 ID 当作数值证据。每个文件对应一条时间线。

默认每秒一行，`--step 15` 改成每 15 秒一行。间断处重置历史。每段先积累 `--warm 36` 行，再要求同一指标连续两行、三个尺度同向超出 `--threshold 3`。评分为两次持续性证据中的较小值，单位与训练模型分数不同。阈值只是示范，应在独立正常或开发记录上校准。输出 `insufficient_history` 表示没有足够的连续采样，`no_alarm` 表示评估期内没有触发，`investigate` 表示要进一步验证。相关指标不直接证明物理原因。

用自己的训练产物接入 AMTrace 或服务级数据

```bash
python -m kernsight amtrace --save-models
python -m kernsight diagnose --profile amtrace --csv host.csv --trusted-model runs/amtrace/amtrace.joblib
python -m kernsight shift --save-models
python -m kernsight diagnose --profile services --method relative --csv services.csv --trusted-model runs/shift/tt.joblib
```

- AMTrace 文件包含单台主机的 `node_id,t_window` 和 [30 个原始特征](../kernsight/amtrace.py)，分钟桶按时间排序。输出的时间是桶标签。
- 服务文件仅含 `time` 和 `服务名_指标名`。服务名不可含下划线。使用相邻整数秒，至少 190 行，每 5 秒聚合。字段见 [TYPES 与 ALIASES](../kernsight/rcaeval.py)。内存以字节计。tt.joblib 是排除 Train Ticket 后拟合的模型，只是演示路径。新系统的指标单位和阈值需单独验证。
- Joblib 使用 pickle，可能执行代码。只向 `--trusted-model` 或 `--models` 传入自己在可信环境训练的文件。通用模式不加载模型。

## 2. 独立验证一个候选修复

在测试副本中给每条请求分配 ID，准备对照版本和候选版本，随机决定每对先运行哪一边。两边输入、初始状态和计时范围一致。根据应用的功能判据填写 `same_result`。采样前固定健康时间上限和最多两个候选的顺序。初筛和复核使用独立输入，保留原始计时。

```bash
python -m kernsight verify --csv examples/verified.csv --limit-ms 0.0681475422
python -m kernsight verify --csv examples/rollback.csv --limit-ms 0.2947178088
```

样例分别来自第一次回放的 2983083430216935 和 1534256815329610 两个种子。使用各自原先的上限。第一个通过独立复核。第二个初筛成功，审计输入揭示输出差异，需要撤回。CSV 列如下。

| 列 | 含义 |
|---|---|
| proposal | 候选名，按第一次出现顺序尝试 |
| phase | probe 初筛，audit 独立复核，每个阶段恰好 10 对 |
| request_id | 输入批次 ID，同一候选不得重复，复核不得复用初筛 ID |
| control_ns、edited_ns | 对照、改动版本的正整数纳秒数 |
| same_result、edited_first | 0 或 1，分别表示功能一致、先运行改动版本 |

`abstain` 表示没有候选通过，`independent_audit_required` 表示仍缺独立复核，`rollback` 表示独立检查失败，`confirmed` 只说明在已提供样本上通过。`order_warning` 提示有一批运行顺序全相同。工具无法检验请求是否真的匹配、状态是否隔离、是否有挑选样本或是否遗漏了重要输出语义。更多假设见[干预协议](trials.md)。
