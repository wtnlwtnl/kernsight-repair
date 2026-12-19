# 拿自己的数据试跑

新版主实验请先看[按首个报警回放范围检验和预览源码修改](range-cli.md)。以下保留通用指标、旧版单点规则、端到端示例和本地干预接口。

请先在仓库根目录执行 `python -m pip install -e .`。第 1、2、4、6 节的命令只读业务输入并输出结果，绝不修改生产系统。第 3 节的 `demo` 和独立的 `repair` 命令能够在本地应用实例中实际切换绑定并复核、撤销。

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

## 3. 从首告警到实际回退

```bash
python run_kernsight_rca.py --research demo
python -m kernsight demo --case double --out runs/double
```

运行后读 `runs/demo/report.md` 和 `runs/demo/evidence.json`。也可以先看[一次完整实测](../examples/demo/report.md)。只需要本地 CPU 和依赖，无需数据集、模型、网络或数据库服务。四个示例分别是单组件回归、双组件回归、独立复核时才出现不兼容输入、只增加请求量。进程里真实执行 SQLite 查询、JSON 渲染和编解码。每个阶段有两个 Python 实现。程序切换执行函数，在复核时通过当前绑定调用，失败即恢复。报告中的 diff 仅展示留下的配置差异，不自动写到磁盘上的服务配置。

同一随机种子固定输入与顺序，不能固定机器耗时。示例中的一次双组件修复通过初筛，复核时数据库耗时比上限高约 4 微秒，控制器撤回了回退。这个现象能说明固定上限对短调用的敏感性。它不计入论文 480 次实验。需要检查计时范围、重复请求和独立正常样本，不要反复调整阈值直到通过。

### 接入可复放的串行程序

[controller.respond](../kernsight/controller.py) 接收当前绑定、上一个版本、截止首告警的耗时和工作量、重建输入函数及结果比较函数。每个组件使用一个接收本组件输入的 Python callable。示意见 [demo.py](../kernsight/demo.py)。

```python
from kernsight.controller import respond, timed_call
from kernsight.jobs import Job, Observation, detect

# previous 和 deployed 为长度相同且顺序固定的 callable 元组。
job = Job(previous)
records = []
for version, counts, payload in isolated_workload:
    job.live = version
    ns, _ = timed_call(job.live, counts, payload)
    records.append(Observation(ns, counts))
    if detect(records) is not None:
        decision = respond(job, previous, job.live, records,
                           replay_input, same_result, seed=7331)
        break
```

- 流开始的 16 次请求用于正常基线。输入计数为每个组件的正整数调用次数。各组件不得有共享可变状态或不可逆副作用。
- `replay_input(seed, is_audit)` 负责为每个执行分支重新生成互相独立但内容一致的输入。应先确定初筛与复核的输入分布，不能根据结果更换测试请求。控制器只切换进程内绑定，不负责回滚数据库写入、缓存或外部 RPC。
- `same_result(control, candidate)` 必须返回 Python 布尔值，每端为按组件排列的列表，每个组件对应其全部调用结果。应验证业务语义，包括缺失值、精度、顺序、类型与异常处理。不要仅判断程序能否返回。
- 首次用 10 个两臂对照块，后续至多一次重试。第二次测试和独立复核各用 10 个四臂对照块。最坏共 100 次任务执行，计时成本与服务时长成正比。每个候选在收集下一批证据前确定。实现和保留的复合实验共用 `measure_blocks`、`certify` 和 `request_second`。
- 自定义输入只能在可信、隔离、单线程的本地副本中执行。功能判据不完备或无可比对照时，请停在诊断阶段。

## 4. 从两个版本生成函数回退候选

```bash
python examples/preview/capture_example.py
python -m kernsight propose \
  --previous examples/preview/previous --before runs/preview/previous.json \
  --current examples/preview/current --after runs/preview/current.json
python examples/preview/incident.py
```

前两条命令展示剖析和静态预览。第一条命令只加载仓库自带的示范模块。第二条命令读取两棵源码树和两份 JSON，在当前版本中按累计时间增量排列**实际修改过的函数**。只预览首位候选。新旧签名和装饰器语法相同时，只替换函数。若不兼容，尝试恢复整个模块，范围见 `scope`。返回 `abstain` 表示没有可构造的候选。`replay_required` 表示需要独立的功能和性能检查。`propose` 不导入被分析的代码，不执行补丁，也不写文件。它还会检查文件校验和、对应请求标记、相对路径和 Python 语法。预览中的 diff 用于审阅，精确字节以重新生成的候选和哈希为准。

对自己的 Python 项目，在各自独立的、已加载对应版本的可信测试进程里执行类似代码。这里的 `operation` 是你已写好的零参数可复放请求。传入两个版本的生产文件变更并集，分别导出 `before.json` 和 `after.json`。同一个请求标记不能保证两边数据相同，需自行保证状态、请求数据、依赖和时钟一致。没有真正加载到这棵源码树的函数会缺席，异步跟踪和多线程调用也可能不全。

```python
import json
from pathlib import Path
from kernsight.profiles import capture

result, record = capture(
    Path.cwd(), ["catalog/orders.py", "catalog/format.py"],
    "same-catalog-request-001", operation,
)
Path("before.json").write_text(json.dumps(record), encoding="utf8")
```

第三条命令演示源码层面的完整流程。它仅使用这一对[教学代码](../examples/preview)。新版本查找每个商品时会重复线性扫描，旧版本先建索引。若首告警发生在发布之后，程序在临时副本中恢复 `positions` 函数，保留 `describe` 的改动，用未开启剖析的请求初筛。若通过，会真正切换进程内函数绑定，随后在复核中加入包含重复编号的目录。新版返回首次出现的位置，旧版字典保留最后一次出现的位置。功能不一致时撤销切换。

[一次初筛记录](../examples/preview/sample.json)的候选在十对请求中都更快，中位降幅 98.9%，但候选用时中位数 216 微秒仍超过事先定的 161 微秒上限，程序在初筛时放弃。记录保留了当时的原始结果。现在示范程序会在决策后额外显示同一个重复编号反例，便于在不同机器上复查。独立的[单元测试](../tests/test_profiles.py)用确定性时钟验证触发撤销的路径。两者均未并入论文的历史项目数据。

## 5. 验证推理路径

在本机自行训练、保存模型后执行这条命令。程序只把原始观测列传给诊断接口，事件标签用于事后核对。模型采用 joblib 序列化，请只载入自己训练的文件。

```bash
python scripts/check_inference.py --trusted-runs runs --data data
```

核对时，留出集 154 台主机的 9,716 个事件在三种配置下的判定、延迟和前一、前三命中均与研究脚本相同。基础模型还逐条比对了所有 9,180 次告警的时刻和前三位名称。RCAEval 采用仅源域校准的 relative 模型和 0.1 校准参数。735 条流中 586 条触发了告警，触发时刻和前一、前三计分均通过核对。触发数包括过早或过迟的告警。计分遇到跨界同分时，离线端会按比例给分，接口只显示一个排序。该配置下没有跨界同分影响得分。

## 6. 两项改动中哪些必须撤销

```bash
python -m kernsight scope --csv examples/scope.csv --limits-ms 7 7
```

[示例 CSV](../examples/scope.csv)用手工构造的整数演示判定，不属于论文测量。当前任务两步共 21 ms，A 与 B 同时回退后每次都是 10 ms。但单独回退 A 在其中 4 个请求上已经达标，所以只有 6 个请求同时支持“双回退足够且两项都有必要”。三种方案都没有取得 9 个支持，结果为 `abstain`。把“单项未能通过检验”当成“已证实单项不够”，这里就会多做一次双回退。

**如何收集自己的数据**

1. 告警时固定两个可逆的候选 A 和 B 以及优先序。A 和 B 代表更改范围，可跨多个函数。先固定两个阶段的健康时间**上限**，例如各自健康中位数的 1.5 倍。示例中的 7 和 7 是上限，命令不会再乘倍数。默认要求各阶段达标。允许上下游转移开销时，预先指定 `--job-only` 只考察总上限。在两种模式下，总时间还要严格短于当前时间的 80%。
2. 用 10 个新请求依次做初筛。每个请求在隔离状态下按随机顺序分派给当前版本 `current`、只退第一项 `A`、只退第二项 `B`、两项都退 `AB`。按实际执行顺序逐行写入。输入副本、缓存策略、比较精度和计时边界由应用确定。请求 ID 必须是非负整数且各批之间不重复。两列时间为正整数纳秒，`same_result` 表示和当前输出语义一致，取 1 或 0。当前版本本身必须完成且为 1。缺少计时的调用不得补成 0。
3. 初筛输出 `needs_audit` 时，另取 10 个新请求，在同一个文件末尾附加 `audit` 行。只复核获选项及其所有子集，包含当前版本。也可全部测量，但不能在复核时重新挑选。复核失败时为 `audit_failed`，通过为 `timing_confirmed`。随附的 `pruned_replay_executions` 是按固定观察值模拟提前放弃后的调用数。
4. 若另有新特性、边界输入或回归测试，用 `--checks panel.csv` 提交表头为 `check,arm,current_pass,candidate_pass` 的功能对照。只纳入基准侧通过的用例，提供互异用例名和获选项名称，例如 `right-endpoint,AB,1,0`。发现一项损失即为 `behavior_loss`。全部保留也只说明 `observed_checks_pass`。没有检查表时不会标记为已保留行为。

这个命令只复核 CSV。它不能保证样本独立、比较顺序随机、候选可安全部署或者未测行为等价。真正切换进程内绑定请参考 [restore.restore](../kernsight/restore.py) 和[双阶段实验](../scripts/linked_jobs.py)。为每次调用提供新输入，对外部写入或不可逆操作禁止使用本地复放假设。具体判据、条件错误界及其限制见[配对检验](minimal.md)。

## 7. 局部回退破坏新功能时

`propose` 增加可选参数 `--loop-cache`。沿用第 4 节两个版本的配对 profile 和哈希检查，只在排第一的变更定义上查找一个可分离的重复计算。若结构与当前模板不匹配，就说明原因并放弃，不放宽到整个模块。命令输出内存中的源码差异，不写入工程。仓库中的订单示例没有这种循环，可用它检查放弃路径。

当前模板仅覆盖一种形式。循环遍历元组，先对其中一个值做条件变换，随后向列表追加元组，元组里恰有一项通过调用得到。若检测到明显的跨变量依赖、跳出循环或外部写入，就不生成建议。候选把变换提取为函数，按输入值与类型复用至多 128 项。缓存属于模块，持续到进程退出或手动清空。只适用于已经审查了以下条件的受控副本。

- 计算是纯的，读取的全局条件在复用期间不变，没有输入修改或其他可观察的副作用。
- 键可哈希且不变，返回对象允许复用，语义不依赖对象身份、调用次数或跨请求状态。
- 已在独立进程和同进程重复输入两种条件下复测输出，核查边界行为、内存、失效条件及性能。

静态过滤无法证明这些条件。若需要跨用户复用、依赖时间、读取权限、修改之前的返回值或持久化状态，请不要采用这个候选。见[真实回退失败后的案例](loop-cache.md)。
