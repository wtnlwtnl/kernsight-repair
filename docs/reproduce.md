# 如何在 CPU 上核查和复现

这里区分三件事。**读数复核**使用仓库里压缩的观测，不下载数据。**重训**需要数据，不要求 GPU。**重新计时**会执行历史代码，受环境影响，应在隔离的可信机器上单独做。目录均从仓库根目录计算。不要把新实验输出到 `results/`。

## 三条复现路线

1. **只核对论文主表的四组实测。** 下载[独立复核包](../paper/recount.zip)，解压后运行 `python -I -S scripts/recount.py`。只需 Python 3.10 或更新版本。它从计时重新计算 1,128 次试验的决策，范围见[随包说明](../paper/recount.md)。
2. **核对全部研究存档。** 在仓库副本中安装下节的研究依赖并运行 `scripts/verify_all.py`。这包括许多未放进主文的对照，不需要下载原始数据。可单独核对[检测](bipec.md)、[修复选择](policy-controls.md)、[原生图像处理](imaging.md)、[输入顺序](interleaving.md)、[下游迁移](fedora.md)和[真实工单](proj.md)。
3. **重新计时或训练。** 优先从[本地订单案例](lab.md)开始。只有验证历史实验时才需要其各自环境、下载和隔离步骤，分见[函数组合](jobs.md)、[时限变化](deadlines.md)、[查询计划](access-paths.md)、[真实包](packages.md)和下文。图表用固定存档绘制，非实时计时。

URL 和版本在相应研究的文档或 `manifests/` 清单中。若上游变更，先核对版本与许可。哈希不符时不要直接拿不同数据替换。

## 一台普通电脑可以先做什么

[独立实验包](../examples/kernsight-lab.zip)直接运行 SQLite 变更，生成可重放的 JSON 文件。在这次云端单核测试里，读取已有记录并解释选择的中位耗时约 0.25 秒，重新跑一遍案例约 1.23 秒。单次核查论文四组结果约 5.79 秒，单次重画主文约 7.39 秒。交互图册下载和查看不需要 Python。见[完整设计、资源数值和分歧](lab-cost.md)。这些读数不能代替在实际笔记本上测试。

## 核对仓库存档

在 Linux 或 macOS 上准备 CPython 3.12，Windows 可用 WSL2。以下为 Bash 命令。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements/research.txt
python -m pip install --no-deps -e .
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=2
python -m pytest
python scripts/verify_all.py
python run_kernsight_rca.py --research demo
```

- [核查程序](../scripts/verify_all.py)会从存档的逐事件观察、随机执行顺序、功能判断和计时记录重算汇总、对照结论及配对区间。`--verbose` 也打印各子实验表格。此步骤不加载模型、不执行历史包、不联网。它不能验证原始测量的真伪，也没有从原始指标重新训练模型。
- 不附训练模型或完整原始压缩包。事件编号用于配对。公开版本、公开代码提交和告警编号可在相应存档中出现。可查阅[主机与服务的观测](../results/units)、[两批修复明细](../results/combined.json)、[不确定性分析](../results/paired.json)、[响应期限](../results/windows.json)。
- 直接跑 demo 会执行小型 CPU 实验，见[使用说明](operations.md)。若只需要核查论文，不需要启动服务、集群、容器或大模型。生成论文需要另装 TeX 和 Poppler，见[构建说明](../paper/README.md)。

### 核对评阅快照的收尾实验

在上述研究环境中执行，只重算归档。三份报告见[固定调用量索引](retained-index.md)、[Chainer 子目录](chainer.md)、[CTest 本机复测](cppperf-replay.md)。最后一条保留预先选中的四项，只有两项完成正式试验。`power` 和 `copy` 只完成过预检，不能计为复测成功或失败。

~~~sh
python scripts/retained_study.py --out results/retained-index --verify
python scripts/chainer_study.py --out results/chainer --index results/index --verify
python scripts/ctest_study.py --out results/ctest --paused power copy --verify
~~~

### 只核查主文串行实验的主要数字

上述虚拟环境激活后使用下面的命令。它们读取已经测得的时钟、顺序和输出检查，无需联网和下载图片。验证程序会在版本或结果改变时退出。正式测量与离线审核所需资源差别很大。

~~~sh
python scripts/serial_images_study.py --out results/serial-images --verify
python scripts/neutral_study.py --cohort serial-images --verify
python scripts/neutral_study.py --cohort shadow --verify
python scripts/neutral_tree.py --out results/neutral --verify
python scripts/neutral_proof.py --out results/neutral --verify
python scripts/neutral_audit.py --out results/neutral --verify
python scripts/priority_study.py --cohort serial-images --out results/priority --results results --verify
~~~

- [S51、S52、S58](guarded-source.md)检查 SQL 对结果有何影响。[S53](self-study.md)检查原项目加速后的三个相关步骤。[S54 至 S57](cppperf.md)覆盖下游包、解释器和 C++ 测试。
- [S59 至 S63](serial.md)从首条告警算起。核心反例与独立 C++ 检查器见[停止时点](neutral-proof.md)。新输入的两组结果见[图像实测](serial-images.md)。
- [S64 至 S68](order-range.md)讨论如何在同一份计时上选择时限。可复算 [715 个半径的反例](order-range-proof.md)与[优先阈值的分支枚举](priority.md)。论文图 9 的互动版保存在[离线图册](../paper/figures.zip)。
- [S69](timeout-rationale.md)从匹配的工作流和提交标识重算词项与语境检查。原始提交说明不随仓库分发。对单条记录可以使用 Node.js 和本地 Git 历史验证。
- [S70](serial-packages.md)从 3,368 次进程运行分别复算提速、总时间、测试收集和执行时限。仅复核时无需安装历史软件包。
- [S71](immediate.md)独立复核立即告警的 4,096 组参数中哪些满足这一组上界条件。

- [S72](neutral-images.md)复核两种任务流的 360 个设置。离线核对无需原图，重新计时才需要 BSDS500 和 DIV2K。
- [S73 至 S74](batch.md)依次复算每个配置的整数计数、每组 20 万次模拟、带截断误差界的递推和 5 组实测的批量结果。检查全部四条命令无需重新运行被测软件。

- [S75](balance.md)的 24 个案例可直接解压 `paper/recount.zip`，执行 `python -I -S scripts/crossing_check.py --csv tickets.csv`。共 1,832 条输入，包含 312 条确认记录和 1,520 条评估记录。核对 3,639 个设置的分母请用完整版的 `balance_study.py`。

## 原版基线和 AMTrace

完整五模块需要单独的兼容依赖。PyRCA 这里只用 HT 分析器。其依赖声明涉及未使用的可选后端，故按实际用到的最小组合安装。建议在独立虚拟环境中操作。

```bash
python -m pip install -r requirements/legacy.txt
python -m pip install --no-deps sfr-pyrca==1.0.1
python scripts/fetch_data.py amtrace
python scripts/prepare_legacy.py
python run_kernsight_rca.py --dataset amtrace-v2-complex --stage all
python -m kernsight amtrace --legacy runtime/models --save-models
python -m kernsight audit --new-cases runs/amtrace/amtrace-events.csv
python -m kernsight ablation
python -m kernsight persistent --save-models
```

下载脚本读取 GitLab 的[固定快照](https://gitlab.eduxiji.net/T2026100559910879/project3136859-388481/-/tree/6bb6977b0ef8549be3994e09fd8c1a9cffb7437a)。指标表由 9 段拼成，分段和拼接结果均需通过 [SHA-256](../manifests/amtrace.json)。预备脚本把必要文件硬链接到原版目录，跨卷时复制。原版入口仍可单独调用。`--stage all` 的末级是模板报告，本次没有下载或运行 14B 权重。

只研究新模型可以省去原版安装与执行、去掉 `--legacy runtime/models` 并跳过 `audit`。这样不会产生原流程的对照结果。先执行 `amtrace --save-models`，然后执行 `persistent`，可复核[持续事件追加告警](persistence.md)的预算选择。主机监测的应用示例见[使用说明](operations.md)。不要向 joblib 相关选项提供从陌生来源下载的文件。

## 外部验证

```bash
python scripts/fetch_data.py rcaeval
python scripts/fetch_data.py both --verify-only
python -m kernsight rcaeval --save-models
python -m kernsight shift --save-models
python -m kernsight bayes --threads 1
python scripts/response_windows.py --data data/rcaeval
python scripts/fetch_data.py external
python -m kernsight dejavu
python -m kernsight nezha
python scripts/nezha_diagnostic.py
python scripts/fetch_data.py nezha-traces
python -m kernsight traces
python scripts/fetch_data.py kubewatch
python -m kernsight kubewatch
```

| 来源 | 下载与用途 | 关键限制 |
|---|---|---|
| [RCAEval](https://huggingface.co/datasets/phamquiluan/RCAEval/tree/8b6c06a7a15bcecdbf70b611a13b789c5925dc17) | 735 份指标和案例索引。留一应用验证，时间窗均为完成的 5 秒桶。 | `shift` 是看过首次结果的扩展。标成 local 的方案使用目标域的独立正常片段。见[贝叶斯对照与差异](bayes.md)。 |
| [DéjàVu](https://doi.org/10.5281/zenodo.6955909) | A1、A2、B、C 各自按时间分割。数据为 CC BY 4.0。 | 同一标签时刻可以有多个根节点，不把并列分数全算命中。 |
| [Nezha](https://github.com/IntelligentDDS/Nezha/tree/d8140101fdb4e7dfb60d3ef9f64706f382b68470/rca_data) | 四天的指标和故障清单，使用本机训练得到的 `runs/shift` 模型。303 个调用文件另下。 | 时间字段冲突和取样范围影响结果。只在已知事件时刻进行调用链诊断。见[外部协议](external.md)。 |
| [KubeWatch](https://doi.org/10.5281/zenodo.20095271) | 3 份处理过的压缩包。仅用训练时间线校准。 | [实际边界](kubewatch.md)按发布数组重建。标签标记异常指标，不能证明因果根因。 |

上面独立调用 `response_windows.py` 会核查存档与本地原始采样时钟。要重建新训练结果的曲线，需先汇集新实验的观测。各下载命令都可用 `--data` 改变上级目录、用 `--verify-only` 离线复核。训练器的 `--data` 则直接指向具体数据集目录。

## 大规模传播实验

先用作者发布的 10 例[复现样本](https://doi.org/10.5281/zenodo.19522409)检查解包和特征计算。完整实验另需[独立发布的原始数据](https://doi.org/10.5281/zenodo.17105974)，压缩文件约 12.52 GiB。脚本顺序读取，不完整展开到磁盘。只跑基础实验不需要它。

```bash
python scripts/fetch_propagation.py --sample
python scripts/prepare_propagation.py --sample
python scripts/fetch_propagation.py
python scripts/prepare_propagation.py
python -m kernsight propagation --save-models
tar -tzf data/rcabench/rcabench-absolute_anomaly.tar.gz > runs/listing.txt
python scripts/propagation_audit.py --listing runs/listing.txt
python -m kernsight propagation --data runs/unmarked-input --out runs/unmarked
python scripts/propagation_audit.py
python scripts/clock_study.py
```

下载断开后可重跑同一命令。若中断特征提取或训练，可在命令末尾增加 `--resume`。文件和代码要与上一次一致。不要把 10 个样例当作独立验证集。实验的时间划分、训练输入和关联规则见[传播协议](propagation.md)。

## 在本地重新执行修复实验

先结束其他训练和计时任务，接通电源并关闭节能模式。固定随机种子可以重复任务和顺序，不能消除系统调度、缓存、内存布局和温度的影响。记录机器信息，保留失败的记录。请在新克隆或独立输出目录执行，不与过去测量混用。

```bash
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m kernsight repair --repeats 30 --seed 50281 --out runs/replay-1
python -m kernsight repair --repeats 30 --seed 77213 --out runs/replay-2
python scripts/live_pruning.py --results runs
```

以上是[订单服务](trials.md)，使用内存 SQLite、渲染和编码例程。第三条命令在新执行中对照完整试验和提前拒绝。若想固定论文中的候选和健康上限，改用 `--results results`。

余下试验会执行第三方 Python 源码。历史代码必须先审阅，再在可信的隔离副本执行。哈希校验保证版本一致，不提供隔离。`--preflight` 也会执行调用，但不产生研究计时记录。Python 环境、单线程限制和输入契约均是协议的一部分。

```bash
python scripts/replay_functions.py --fetch --check-only
python scripts/replay_functions.py
python scripts/replay_jobs.py
python scripts/factorial.py
python scripts/calibrate_jobs.py
python scripts/mixed_releases.py
python scripts/compare_sets.py --decisions runs/sets.csv
python scripts/monitor_study.py --decisions runs/monitors.csv
python scripts/pilot_study.py --source mixed
python scripts/linked_jobs.py --decisions runs/pipelines.csv
python scripts/pilot_study.py --source pipelines
```

这组试验逐次回答[孤立的函数能否变快](function-replay.md)、[组合后能否定位并完整回退](jobs.md)和[既有优化又有退化时会不会抵消](mixed.md)。从真实变更提取的函数体运行在同一个依赖版本里。模拟的组合发布均非生产事故。混合发布额外测量了所有组合，用于独立评估每个策略可能遗漏的机会。实际响应不需要执行完整评估。

- [告警对照](monitors.md)先测独立的无发布轨迹，再对照同一发布前缀上的告警规则和排序方法。每个子步骤均可用 `--out results/monitors --verify` 复核。
- [范围对照](minimal.md)把同一请求下的每个可行子集放在一起，逐个比较最小通过项、多项联合检验和提前放弃。用 `python scripts/compare_sets.py --out results/mixed --verify` 复核。
- [上下游相互影响](pipelines.md)使用独立的两阶段作业，只依赖本地 Python 环境。可单独执行 `linked_jobs.py`，或用 `--out results/pipelines --verify` 复核。

```bash
python scripts/published_timings.py --fetch
python scripts/replay_packages.py --fetch --check-only
python scripts/replay_packages.py --preflight
python scripts/replay_packages.py
python scripts/replay_history.py --fetch --check-only
python scripts/replay_history.py --preflight
python scripts/replay_history.py
python scripts/replay_history.py --verify-source
```

- 第一个命令只是审查 SWE-Perf 原有的 140 组计时。接着对 SymPy 的全部 20 个任务执行完整包回放，每次调用启动新解释器，记录的是测试体的时间。[设计与兼容性](packages.md)说明为何要冻结测试，以及一次 API 不兼容如何计入分母。
- [三个历史问题](history.md)沿真实时间方向比较疑似引入提交和第一父提交。用独立数学检查及本次提交的新测试评价候选。每个案例的源码编辑由校验后的两个完整快照在临时目录生成。`--verify-source` 在有这六个快照时可重算源码差异及选点。
- 混合发布、两阶段任务、完整包和历史问题的计时程序在中断后均可添加 `--resume`，保留原目录、原代码和机器配置。未完成的测量不能当成 0 秒。完整包和历史实验的总开销可能达到数小时，可以先读存档。

[预算分配方法](pilot.md)把选择与最终确认拆开，在 80 次调用的最坏上限下考察三个可能改动里的任一单项或双项。用 `python scripts/pilot_study.py --root results --source mixed --verify` 复核。改为 `--source pipelines` 对应双阶段试验。

### 从用户报告出发的版本复现

[13 个原始方向工作负载](reports.md)依赖与早期仓库配套的四套解释器和包。按该页给出的命令从固定清单建环境，下载并检查目标，再分别执行端点预检、计时和源码核验。这里用命令 `python scripts/replay_reports.py --out results/reports --verify` 能从存档核对决策，无需安装旧解释器。一个历史工单可以包含多个工作负载，不能把它们计成多个项目。

## 开销和边界

各研究使用不同的候选和计时协议。查看新结果时按实验的执行顺序与输出路径读取，不要将新一轮的局部观测和旧的汇总混在一起。离线复核命令针对仓库里成套的结果。之后重新采集的计时可能产生不同结论。

[核心开销](../results/cpu.jsonl)和[补充开销](../results/extra-cpu.jsonl)以 Linux 进程统计记录。可用以下方式自行记录。`wall_s` 是命令总历时。`peak_process_mib` 记录 Linux 在等待子进程时报告的最大单进程驻留量。`user_s` 和 `system_s` 来自 `RUSAGE_CHILDREN`，只覆盖能被这次等待计入的进程。另一个回收器接管的隔离子进程可能缺计，尤其是编译器和长时间运行的历史版本。不要把这两列相加当作完整工作量，或把单进程驻留量当作全机所需内存。

```bash
python scripts/profile_run.py runs/cost.jsonl -m kernsight demo --out runs/timed-demo
```

本次实验使用 Linux x86-64、AMD EPYC 9V74，环境配额 4 核、16 GiB。比较模型通常只给两个 OpenMP 线程，修复计时固定单线程。只核查存档或运行示例不要求下载大数据，若保留所有原始压缩包、解压文件、缓存和历史解释器，建议分批执行并按各数据源预留空间。单是 RCA 面板的数据归档就超过 10 GiB。数值是这台受限服务器上的实测，笔记本能否达到同样速度需在本机测量。

在没有子进程回收服务的 Linux 容器中，长时间反复启动隔离环境会让已经退出的进程占用进程表。可在计时器外层使用 `python scripts/sandbox_series.py scripts/profile_run.py runs/cost.jsonl ...`。它只等待本命令派生的进程，不改变工作负载的隔离或超时参数。对已经启动的进程没有作用。
