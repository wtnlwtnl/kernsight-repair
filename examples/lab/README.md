# 在本机做一次可复查的修复实验

只需要 Python 3.10 以上的标准安装，包含 sqlite3。先把文件
`kernsight-lab.zip` 下载到一个本地目录，在这个目录里执行命令。
无需解压、安装包、联网或 GPU。可以用压缩软件检查源代码。

## 先读同一份已保存记录

~~~sh
python -I -S kernsight-lab.zip sample --protect none
python -I -S kernsight-lab.zip sample --protect returns --explain
python -I -S kernsight-lab.zip sample --ordered --protect refunds
~~~

前两次读取的记录相同。只保护整个作业时，保留建立订单索引的建议。
保护退货查询时还需建立退货索引。第三条读取的是不同调度方式的另一份记录。
命令会重新确认告警、排序、请求顺序和计数，不会重跑 SQL。

## 重做实机计时

~~~sh
python -I -S kernsight-lab.zip lab --prune --protect returns --save local.json
python -I -S kernsight-lab.zip receipt local.json --protect none
python -I -S kernsight-lab.zip receipt local.json --protect all --explain
~~~

第一条在独立的内存数据库中运行四条查询。它在旧版本和变更后的版本上监控耗时，
按照查询超时的持续程度和贡献给两处索引改动排序，实际执行候选，
核对结果后在副本上试用推荐方案。没有访问外部数据库。记录另存到新文件，
已有文件会保留。第二、三条只读这个新文件。

计时随机器和负载变化，可能没有告警、没有足够证据或者只支持初始要求。
`suggested_edits` 为空时，表示对指定的要求没有建议。没有任何输出授权线上改动。
要试用允许部分回答的模式，将第一条命令中的 `--prune` 换成
`--ordered`，另选一个新的输出路径。决定使用哪种模式后再开始计时。

默认在同一通道连续两次超阈值时报警。可以在第一条命令中加
`--detector three`，要求连续三次。也可以加 `--detector rank`，
同时检查读数相对历史的排名。后一种方法只监控预热后的最多 24 次请求。
它的误报上界要求未变更的读数可交换，负载漂移、时间相关等都可能破坏这个条件。
过早报警会中断这次实验。比较时请保留每次运行的记录。

## 保留旧版本一起测

~~~sh
python -I -S kernsight-lab.zip lab --detector paired --prune --protect returns --save paired.json
python -I -S kernsight-lab.zip receipt paired.json --protect returns --explain
~~~

每个监控请求再跑一次旧版，随机决定先后次序。若同一请求下，新版的相对耗时
既超过设定门槛又比旧版高，记一票。连续八票才报警。
`monitoring_executions` 列出参考期、新版和额外旧版的执行数。
`decision_executions` 单列报警后的开销。实际次序取决于随机抽签，
同一个种子也可能不同。重读文件会原样核对，不重新抽签。

这种方法要求变更前先后次序的随机分配不改变两个执行位置的耗时分布，
还要求确认阶段的新请求独立同分布。长时间的间歇性问题可能漏报。
配对模式支持 `--prune`，不支持 `--ordered`。
若要对比多次实测，请给每次另取新的文件名，保留全部结果。

## English

Run the ZIP directly with CPython 3.10 or later. The first set of
commands checks the two included records. The second set creates
an in-memory order and refund workload, measures an actual change
in its SQLite access paths, tests reversible index candidates on
disposable copies and saves a new local JSON record. Query that
record again to compare requirements on the same observations.
Empty advice means the requested choice is unsupported. No external
database or network is involved. The only persistent output is the
new file requested with `--save`. Runtime observations may differ.

Use `lab --detector three` for three consecutive high readings on
one channel. `lab --detector rank` requires both large and unusually
high-ranked readings. This finite-horizon mode requires exchangeability
under no change for its false-alarm bound. Workload drift and temporal
dependence can invalidate the bound. The default is still `two`.
An early signal stops the experiment. Do not retry until a desired
answer appears. Keep all attempts if comparing detectors.

`--detector paired` reruns the old snapshot once per monitored
request. A fresh coin chooses execution order. Eight consecutive
positive votes trigger a report test whose cutoff depends on the alarm
position. It is compatible with `--prune` only or a dense test,
and cannot be combined with `--ordered`. Before the change,
assignment must leave the joint distribution of physical slot
times unchanged given prior history. Confirmation still needs
independent identically distributed rows. Intermittent changes
can be missed. Replaying the receipt uses the saved order.

## 测量顺序会改变结果时

~~~sh
python -I -S kernsight-lab.zip sample --serial
python -I -S kernsight-lab.zip lab --detector serial --save serial.json --protect returns
python -I -S kernsight-lab.zip receipt serial.json --opposite --protect none
~~~

首条复核一次真实的拒绝。第 32 个请求已经报警，试跑提出两个索引一起建。
3 个必要条件中最弱的只有 4 票，需要 11 票。即便所有受测输出都一致，
也不能排除少建一个索引已经足够。记录的 64 次执行包括 12 次试跑和
52 次确认，监测的 48 次另计。计数不含建库、索引准备或额外行为检查。

第二条重新做一次实验。先用 16 次旧版本运行确定参考值，此后最多 24 次
把新旧版本以随机顺序各跑一遍。连续 8 次异常，或 11 次里有 10 次异常才报警。
确认时同一请求上的所有版本共用一次随机选择，按预定顺序或完全倒序运行。
不兼容提前跳过、部分回答、改变数值范围或事后重排请求。

第三条只读取第二条的文件。默认询问的是，在确认实验实际经过的每个状态，
把两种可能顺序的票合在一起，是否每个条件都能得到严格多数。
加 --opposite 还要求只看每次未执行的另一种顺序也能得到严格多数。
实际只能观测其中一种，因而这里的结论有出错风险。它不预测重新跑一轮或未来的流量。
上界依赖变更前相同代码的两次执行不受标签分配影响，确认前的随机位独立，
每次当前随机选择不会提前影响状态。重复运行再挑结果会破坏保证。
文件可以重算决定，无法证明随机位的来源或计时的真实性。

### 在确认后查询数值范围

先选好 `serial-range` 再执行同一套随机顺序实验。保存后的记录可以离线查询。

~~~sh
python -I -S kernsight-lab.zip lab --detector serial-range --save limits.json
python -I -S kernsight-lab.zip receipt limits.json --radius-bp 500 --protect returns --explain
~~~

第二条把允许变化的半径设为 500 个基点。节省要求可以在 15% 到 25% 之间，
总时限和选中的步骤时限各自在参考时间的 1.45 到 1.55 倍之间。
`scope.radius_bp` 是本次最多能覆盖的半径。即使某个更大的粗网格点通过，
它也覆盖更小的半径。没有建议或范围不够都会返回空列表。

半径大于零时，同一个请求必须满足所有命中和排除条件才算一票。
`confirmation.joint_scores_bp` 保存每次可支持的最大半径，−1 表示连起点也未同时通过。
`steps_and_votes` 中每一对数值给出步长和票数门槛。
例如 [500, 20] 表示在 500 的正整数倍上需要 20 票。
`--opposite` 仍只适用于半径为零的请求。原有 `serial` 记录保留原有范围。

### 已经知道一个关键容差时

例如团队想知道节省要求在 15% 到 25% 之间变化时能否保留同一套建议，
还想在实验后查其他范围。把关键容差在启动前记入同一次实验。

~~~sh
python -I -S kernsight-lab.zip lab --detector serial-priority --priority-bp 500 --save chosen.json
python -I -S kernsight-lab.zip receipt chosen.json --radius-bp 500 --protect returns --explain
python -I -S kernsight-lab.zip receipt chosen.json --radius-bp 250 --protect none
~~~

`--priority-bp` 接受 1 到 2000 的整数，仅在实验开始时设置一次。
`--radius-bp` 则查询已经取得的范围。前者不保证一定能回答后者。
若进入确认，`priority_votes` 是关键点需要的联合票数。
初始要求通过后，`priority_hits` 是实际联合票数，
`grid_radius_bp` 是不使用关键点时原本可覆盖的范围。
`scope.radius_bp` 给出最终可查询的最大半径，仍需通过输出检查。
基础程序和关键点程序使用相同执行次数。记录能检查步骤与计算是否一致，
不能证明实验者事先做过承诺。请保留未编辑的原始记录。
不要根据结果选择另一个关键点，或反复拿多个结果挑选最宽者。

The preferred radius must be set once before observing the run.
The grid and the extra check share the same rows. A new question
can use any smaller radius within the reported interval. Replay
does not let you select another preference or establish when the
file was written. An opposite-order assertion is available only
at radius zero.


### 交替出现轻重请求

给任一种 `serial` 模式增加第二个监测窗口时，用 `--skip-idle`。先确认[需要的对称性假设](../../docs/lab.md#快慢请求交替时怎样判断变点)。该开关不会减少每个请求的版本调用数。额外窗口可能更早报警，也可能增加误报。

~~~sh
python -I -S kernsight-lab.zip lab --detector serial --skip-idle --save quiet.json
python -I -S kernsight-lab.zip receipt quiet.json --protect all
~~~
也可单独选 `--immediate`。它在首次有效信号达到阈值时停止，必要时收紧修复确认条件。参见[立即告警](../../docs/immediate.md)。
