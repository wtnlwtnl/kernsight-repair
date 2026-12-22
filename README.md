# KernSight-Repair · Rust

**[打开当前英文论文（PDF）](rollups/manuscript/article.pdf)**

*Beyond the first match in performance regression triage*<br>
Evidence from common-parent builds of the Rust compiler

这是 `research/rust-rollups` 分支唯一在准备投稿的论文，目标期刊为 *Empirical Software Engineering*。正文和技术附录已分开排版，供作者审阅，尚未投稿。根目录下的 `paper/` 和 `REVIEW.md` 保留上一项研究，供追溯。

**一批改动同时合入，查到影响范围最大的那个就够了吗？** Rust #165760 里，24 个改动一次合入，158 项编译任务出现指令数上升告警。能重现最多告警的改动覆盖了 81 项。其他改动还能单独重现 54 项。后来团队撤回第一项，前一组中 76 项出现改善告警，后一组没有一项出现改善告警。

| 要做的决定 | 能从研究中得到的答案 |
|---|---|
| 是否值得继续查 | 351 次合并中有 177 次出现上升告警。73 次有完整记录，其中 31 次能找到额外匹配。换成指令数和 CPU 周期同时告警，符合筛选条件的 16 次中没有一次能找到额外匹配。 |
| 什么时候可以停 | 汇总数可信时，重放 73 次合并只需打开 831 份对照报告中的 85 份，就能判断每批是否有额外匹配。这里节省的是查阅次数。 |
| 找到匹配后改什么 | 在上述案例中，[替代实现](rollups/repair/fusion/README.md)保留了检查的四项行为，并在指定输出形式下满足五项指令预算。改变编译输出后，两项再次超标。指令数的下降也不保证实际耗时缩短。 |

[中文复核手册](rollups/guide/reviewer.pdf) · [技术附录](rollups/manuscript/supplement.pdf) · [可编辑稿](rollups/manuscript/editable.zip) · [下载离线复核包](https://raw.githubusercontent.com/wtnlwtnl/kernsight-repair/research/rust-rollups/rollups/review.zip)

**从原项目到现在**　最初的五个模块仍然保留。Rust 研究沿用了发现变化、查找原因、验证修复三个目标，重新实现了实验流程。[逐步对照](rollups/STUDY_CHANGES.md)说明各阶段怎样调整。[研究说明](rollups/README.md)和[文献对照](rollups/LITERATURE.md)解释为什么这样做。

离线阅读时解压复核包，打开 `index.html`。选择「选一条告警看完整过程」，可以从合入前后的曲线一路查到真实撤回和各版补丁，导出这一项的报告。可以从中文手册进入案例，也可以在英文全文中点开带下划线的数字，检查对应数据。

<a href="rollups/manuscript/article.pdf"><img src="rollups/overview.svg" width="760" alt="论文图 1。Rust 批量合并的 158 个告警中，81 项由单个改动重现，54 项由其他改动额外重现，23 项没有单项匹配。"></a>

图中每格代表一个编译配置。橙色是第一轮排查会漏掉的 54 项，空格是所有单项都未重现的 23 项。匹配只提供进一步调查的线索。

### For reviewers

This branch studies Rust performance alerts, decisions to stop investigating and the effects of candidate repairs. Start with the [current manuscript](rollups/manuscript/article.pdf). The [artifact guide](rollups/ARTIFACT.md) and [reproduction instructions](rollups/REPRODUCE.md) refer to the study under `rollups/`. The [appendices](rollups/manuscript/supplement.pdf) accompany this article. The separate `paper/` directory is historical.

Two quick checks use only Python 3.11 or later.

```sh
cd rollups
python -I -S src/independent.py
python -I -S triage.py triage-example.json --witnesses
```

<details>
<summary>历史工作 · Earlier project and experiments</summary>

## 历史工作

一次发布让两处代码都变慢。回退第一处，作业总耗时就能回到限额内。**什么时候值得再回退第二处？** 这个项目把变点检测、原因排序和实际干预接起来。它用同一批新请求检验哪些单项或双项修改足够，哪些更小的修改达不到目标。只在证据覆盖的要求和数值范围内给出建议。

[英文论文](paper/main.pdf) · [补充材料](paper/supplement.pdf) · [可编辑 LaTeX 包](paper/editable.zip) · [主文图册与 CSV](paper/figures.zip) · [研究定位与投稿要求](docs/positioning.md) · [离线复核包](paper/recount.zip) · [中文交互例子](paper/deadlines.html) · [实机小实验](docs/lab.md)

## 先判断方法是否适用

| 你关心的问题 | 先看这里 |
|---|---|
| 只看总耗时会错过什么 | [347 个 C++ 历史提交](docs/cppperf.md)和[总耗时与局部时限的分歧](docs/headroom.md) |
| 为什么要分开验收 | [195 个提交说明](docs/timeout-rationale.md)与[25 个下游包的分阶段复测](docs/serial-packages.md) |
| 一次告警后怎样定位并排除更小的修复 | [实例](docs/lab.md)、[最小性的证据](docs/structure.md)和[三阶段实测](docs/serial-images.md) |
| 先后执行会改变耗时怎么办 | [单次发布的随机顺序试验](docs/serial.md)和[快慢请求交替的检测](docs/neutral.md) |
| 测量后再选择时限可靠吗 | [错误路径的精确计数](docs/order-range-proof.md)和[允许保留一个优先选择的方案](docs/priority.md) |
| 快速回退会不会改变行为 | [SQLite 真实查询的失效例子](docs/guarded-source.md)和[项目的三项实际优化](docs/legacy-speed.md) |

## 在自己的电脑上试一次

下载[标准库实验包](examples/kernsight-lab.zip)，在下载目录里用 Python 3.10 或更新版本直接执行。无需解压或安装依赖。前两条对同一份记录提问，第三条真正创建临时数据库、监控、定位、试装索引和复查结果。第四条检查新记录，计时可能因机器而异。见[运行说明](examples/lab/README.md)。

~~~sh
python -I -S kernsight-lab.zip sample --protect none
python -I -S kernsight-lab.zip sample --protect returns --explain
python -I -S kernsight-lab.zip lab --prune --protect returns --save local.json
python -I -S kernsight-lab.zip receipt local.json --protect all
~~~

运行第三条命令时可以加 `--detector three` 或 `--detector rank`，另选一个保存文件名。
[120 轮实测](docs/rank-alarm.md)比较这两种方法与默认规则。如果能保留旧版本，
`--detector paired` 会随机安排每一对新旧版本的执行顺序。
它[按首次报警的时间决定需要多少确认票](docs/shadow.md)。额外的监控会增加开销，短暂的变化可能漏报。

若担心前一次执行影响后一次，可以去掉 `--prune`，加 `--detector serial`。
这个[顺序随机试验](docs/serial.md)在确认时逐个请求抽签决定版本顺序。
它的结论只针对实验中实际经过的状态。运行
`python -I -S kernsight-lab.zip sample --serial`，可复核一例双索引足够快、仍然拒绝推荐的真实记录。

若能满足[条件符号假设](docs/neutral.md)，在三种串行试验中加入 `--skip-idle`，可以让两个都很快的请求不打断已有证据。也可以单独选 [`--immediate`](docs/immediate.md)，立即报警并在必要时收紧修复的通过条件。新告警可能来得过早，因此默认仍用原检测器。

## 按图查数

下载[图册包](paper/figures.zip)，完整解压后打开 `index.html`，不需要联网。图 4 有一个滑块，能按 0.01 个百分点查看要求范围变化时，三种策略各自保住多少答案。图 9 可以按前后顺序一步一步检查某个报告如何通过，又为何出错。表 I 中不同任务覆盖的阶段数不同。包内有每幅图的 PDF 和 SVG、18 份 CSV、原始计时或汇总数据，以及[独立重画方法](paper/figures.md)。

## 在自己的电脑上复核

下载 [约 10 MB 的 ZIP](paper/recount.zip) 解压，或者直接在仓库根目录用 Python 3.10 以上版本运行。无需 GPU、网络或第三方包。

~~~sh
python -I -S scripts/recount.py
python -I -S scripts/recount.py --csv cases.csv
~~~

脚本从原始计时重新判定报警、排序、试跑提议、确认和独立复测，逐项核对 1,128 次试验。第二条命令只在新路径写入明细。也可以打开包内的 `deadlines.html`，在三个案例里切换需保护的阶段。详见[字段释义与范围](paper/recount.md)。

## 哪些比较最重要

表内分数为在独立复测中得到支持的完整方案数 / 发出的完整方案数。**所有试验**列包含过早报警、未报警、无候选和确认失败的情况。完整指覆盖三个阶段时限的全部八种选择，数值要求维持初始设置。

|测量|所有试验|固定操作|看一个阶段做选择|按时限组合选择|
|---|---:|---:|---:|---:|
|历史函数组合，首次运行|336|115/116|156/159|156/159|
|同样调用次数，重新运行|336|129/130|169/173|179/183|
|每个阶段调用一次|336|104/106|152/155|152/155|
|原生图像处理，新照片复测|120|35/38|48/52|53/58|

前三行使用相同八个历史例程的不同组合，不能当作 1,008 个独立故障。单阶段判断在两组中追平了完整规则。图像试验在随机安排的时段分别运行三种方案，即使规则相同也可能得到不同结论。完整规则也有代价和失败场景，详见[策略对照](docs/policy-controls.md)、[实机运行](docs/physical.md)、[配对区间](docs/assignment.md)与[适用范围](docs/positioning.md)。

## 从告警走到修复

- **检测**按实际可见的时刻记首个报警。提前报警也会消耗机会。[多种检测方法](docs/alarms-to-rules.md)在后续步骤共享同一套试跑和判断流程。
- **定位**用时长变化或数据库查询计划给候选排序。排名只决定先试什么。只有实际干预能检验这次修改在特定负载上是否有效。
- **修复**在副本上比较当前程序、候选和更小的改动。每个方案要通过行为检查和独立计时。[PROJ 真实工单](docs/proj.md)中，两个视图的修改在确认阶段总耗时 13 次全达标，但只有 9 次满足全部时限，未达到 10 次的门槛，因此没有发出建议。
- **证据边界**区分已知补丁的缩减、可回放的版本切换和未知缺陷的发现。这里的干预不会自动部署。历史告警、弱标签、候选排序和解释文本本身均不能证明线上故障已经修好。

## 实验和代码入口

| 想核查什么 | 直接入口 |
|---|---|
| 一次运行如何生成可查询的修复建议 | [本地运行](docs/lab.md) · [命令行](docs/deadline-cli.md) · [核心判定](kernsight/deadlines.py) |
| 一个阶段的判断何时不够 | [反例与证明](docs/structure.md) · [策略比较](docs/policy-controls.md) · [测量开销](docs/deadline-cost.md) |
| 换一个检测器会改变多少最终建议 | [报警到修复](docs/alarms-to-rules.md) · [BIPeC](docs/bipec.md) · [MongoDB 人工处置](docs/mongo.md) |
| 快任务多时会漏掉多少修复 | [配对信号](docs/neutral.md) · [360 个设置的实测](docs/neutral-images.md) · [提前报告的条件](docs/immediate.md) |
| 许多发布一起筛选后，错误会占多少 | [批量决策与结果](docs/batch.md) · [保证与数值界](docs/batch-proof.md) · [代码](kernsight/batch.py) |
| 性能恢复能否与功能正确区分 | [真实工单](docs/reports.md) · [pytest 夹具](docs/fixture-index.md) · [资源检查](docs/live-path.md) · [32 个下游包](docs/fedora.md) |
| 离线复核、重新计时、训练原模型需要什么 | [分层复现指南](docs/reproduce.md) · [论文与图](paper/README.md) · [原始数据接口](docs/native.md) |

## 原有五阶段路径

保留 [KernSight-RCA Agent](UPSTREAM.md) 的五阶段基线。新路径只从已到达的指标计算证据，单独评估干预效果。

- [评测协议](docs/protocol.md) 固定了主机划分、跨应用测试、首告警计分和修复验证方式。
- [原始代码入口](run_kernsight_rca.py) 保留 `--stage all` 的五阶段流程。
- [数据恢复](scripts/fetch_data.py) 使用 GitLab 历史版本的 AMTrace 和 RCAEval 作者发布的指标，下载后核对 SHA-256。原始数据不进仓库。

在 Python 3.12 虚拟环境中执行

```bash
python -m pip install -e '.[test]'
python -m kernsight demo --out runs/example
python scripts/fetch_data.py both
python scripts/fetch_data.py both --verify-only
```

AMTrace 使用指标规则生成的弱标签。RCAEval 的注入记录可以评估定位，但两者都没有真实修复结果。修复结论需要独立运行实验。仓库所有者已确认取得原作者和团队的公开授权，适用范围见[来源说明](UPSTREAM.md)。

### 基线和扩展实验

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

[计分审计](results/legacy.json) · [AMTrace 主结果](results/amtrace.json) · [跨应用结果](results/rcaeval.json) · [探索性校准](results/shift.json) · [受限修复验证](docs/trials.md) · [原版加速与一致性](docs/legacy-speed.md) · [用原项目自身验证告警、定位与修复](docs/self-study.md)

</details>
