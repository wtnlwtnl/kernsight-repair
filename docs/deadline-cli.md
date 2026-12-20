# 在同一组验证里回答“哪道时限要求多改一处”

[实例输入和完整输出](../examples/deadlines/) · [统计定义与所有对照数据](deadlines.md) · [只验证同一动作的稀疏方案](range-cli.md)

## 跑通论文里的第一例

在项目根目录里安装项目。下面的命令只读 CSV，在笔记本 CPU 上就能重算。不会下载代码、修改程序或连接服务。

~~~bash
python -m pip install -e .
d=examples/deadlines
kernsight deadlines --history "$d/history.csv"
kernsight deadlines --history "$d/history.csv" --blocks "$d/blocks.csv"
kernsight deadlines --history "$d/history.csv" --blocks "$d/blocks.csv" --checks "$d/checks.csv" --protect C
kernsight deadlines --history "$d/history.csv" --blocks "$d/blocks.csv" --checks "$d/checks.csv" --protect AB --radius-bp 500
~~~

这是第一次混合发布实验中事后选来说明原理的第 4 例。A、B、C 分别是 pandas 里的分组去重计数、查找最后一个有效下标和标记重复记录。使用同一套依赖连接三个历史函数，并人为构造一次同时切换三个实现的发布。A 和 C 的变化方向与历史优化相反。三段都在同一个进程执行。这里没有真实用户订单或线上发布。

第 27 个请求触发告警。A 的耗时相对基准超出了约 12 毫秒，C 超出了约 1 毫秒，B 得到了改善。工具按 A、C、B 排序。3 个独立试跑请求各比较 7 个版本，此时确定一个规则。接着在 13 个新请求上各跑当前、A、C、AC 四个版本。全程共计 73 次决策执行。监测、计时以外的功能检查、独立评估和安装准备另计。

|必须满足各自时限的阶段|提交人工检查的动作|在申请什么|
|---|---|---|
|无、A、B、AB|A|只回退分组去重计数就够了|
|C、AC、BC、ABC|AC|A 和 C 一起回退才达标，单独回退 A 或 C 均不够|

不同列里的字母分别指时限和动作。例如只保护 C 的时限，也必须修 A 才能满足总目标。两种情况下都要求总时限和严格节省幅度。工具只判定选中的候选与它的子集。其他地方也可能有办法。

默认要求严格节省 20% 以上，耗时至多为相应基准的 1.5 倍。这个实例还支持同时调整数值，最大半径为 926 个基点，即 9.26 个百分点。最低节省幅度可独立选在 10.74% 到 29.26% 之间，总时限和启用的各段时限各自可取基准的 1.4074 到 1.5926 倍。指定 927 时工具会返回范围外，没有推荐。这里讨论同一工作负载、计时条件和依赖下的一条预先选定规则，不能把证据转给其他实现或负载。

每个候选都有 6 个额外功能检查，包括空值、重复下标、多列联合键、全部缺失的输入。它们是写示例时补做的检查，没有参与选例前实验的计分。[检查代码](../scripts/deadline_example.py)通过固定的历史函数和人工明确的期望值执行。核查存档不需要执行任何旧函数。

## 读自己的记录

1. 准备有两到三个串行阶段的任务，每一阶段有一项可独立撤销的变更。调用次数和负载分布在修复实验中固定。对两阶段任务加 `--slots 2`，移除所有 C 的输入列。各文件按示例保留表头，计时为正整数纳秒。历史的前 16 个正常请求用于基准，之后至多再监测 64 个请求。
2. 只给 `--history`。出现告警后请保存返回的 `plan_sha256`，之后每次用 `--pin` 指定。这样可以核对首次报警前的历史和协议。它不证明调用独立，也无法阻止事后篡改试跑文件。
3. 每轮准备一个新输入，使用隔离副本和随机执行顺序完成 `next_arms` 的所有版本。手工或由业务测试工具记录每一行。请求 ID 在块文件内唯一，同一请求的所有行必须连续。结果与已核对的当前版本一致时填 1，否则填 0。历史 ID 和试跑 ID 在各自的文件内编号。
4. 把新块追加到文件，传给 `--blocks`，重复到 `next_arms` 为空。试跑决定一条规则后无法重选，完成确认需要固定轮数。不要依据中途的数值提前认可。缺行、错版本、重复 ID、跨越停止点或对照失败都会使输入无效。
5. 仅在 `needs_checks` 状态检查 `check_arms` 里的所有版本。给每个版本准备同一组事先选定的检查，使用同一个名称标识同一项检查。当前版本必须通过。所有候选的结果汇总在一个 `--checks` 文件中。若主方案的检查失败，工具不给出建议。如果仅另一条分支失败，完整规则撤销，只可能保留全阶段、原数值下的主方案。
6. 查看 `review_candidate` 和 `certificate`。用 `--protect none`、`--protect all` 或阶段字母指定时限，用 `--radius-bp` 查询变化半径。后两项只读取同一条已验证规则，不重跑选择。没有候选时应保持当前版本。任何建议都需要评审。该命令不会发布、写数据库或修改文件。

单次确认的 5% 概率界依赖于冻结试跑后对独立同分布的配对请求做检验。更换负载、修改代码、尝试多个协议后选最好的，或把应用切换到不同计时方式，都超出该界的适用范围。功能检查不能证明语义等价。

## Inspect the votes offline

[Download the HTML](../paper/deadlines.html) and open the saved file.
It uses no network resources. The top right switches between Chinese
and English. Each vertex pairs a protected set on the left with the
frozen choice on the right. Edges change one requirement. Use either
the diagram or the three stage buttons to select a set. Green cells
show votes for the row label. The two votes against single edits do
not need to occur on the same input. Clicking a set explores only the
evidence for that set. Reporting the full rule still requires all eight.

[![Eight deadline choices and their matched votes](../paper/deadlines-preview.png)](../paper/deadlines.html)

* Discovery 4 is the opening example. At 9.26 percentage points,
  inspect C. Going one basis point further loses a required miss by
  C alone. This affects C and BC.
* Discovery 147 illustrates why a single toggle cannot represent
  every pilot. A, C and AC each appear as an answer.
* Discovery 446 is a failure at the confirmed radius of 2.96 points.
  With A and B protected, the B action hits on 10 of 13 confirmation
  requests and only 5 of 20 assessment requests.

Each CSV row preserves nanoseconds and the exact input identifier.
Import the identifier as text in spreadsheet software. The last
columns include twice each reference median to avoid rounding.
Positive signed basis points tighten the required saving and lower the
caps for hits. Negative values loosen them for the separate miss test.
All actions displayed here passed the behavioral checks.

~~~bash
python paper/atlas.py --verify
# Optional, with the Playwright Python package and a local Chromium
python paper/check_atlas.py
~~~

The first command regenerates the evidence and checks the embedded
page against it. The second checks the browser implementation for
all 96,048 combinations of release, deadline set, radius and panel.
It also exercises keyboard selection, export and layout widths.

给带有完整检查结果的命令加上 `--explain`，可以查看使两处回退同时必要的最少时限、可保留单项的放宽方式和每个步骤的影响范围。[两条时限的上界](structure.md)取决于所有组合使用同一批确认请求。只保留原始要求的结果无法支持这样的解释。
