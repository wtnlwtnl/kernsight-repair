# 从首告警到试修，四个查询、两处改动

这个示例在内存数据库里运行，不需要下载数据或模型。它演示同一份修复证据怎样回答不同的值班问题。论文的数据库试验另有固定协议和独立评估，教学示例单独计数，不能并入真实缺陷或带独立评估的试验。

## 只下载一个 ZIP

用 [kernsight-lab.zip](../examples/kernsight-lab.zip) 可直接在自己的电脑上重新计时。前提是有标准的 Python 3.10 或更新版本，包含 sqlite3。只使用 Python 标准库，源代码和三份记录都在包内。详见[四条命令的说明](../examples/lab/README.md)。先保存文件，再在下载位置运行。

~~~sh
python -I -S kernsight-lab.zip sample --protect returns --explain
python -I -S kernsight-lab.zip lab --prune --protect returns --save my-lab.json
python -I -S kernsight-lab.zip receipt my-lab.json --protect none
~~~

这三个命令和完整仓库共享同一份本地实验代码。`sample` 仅限独立包使用，`--ordered` 会切换到第二份实测记录，`--serial` 读取第三份。如果只下载了源码，可在根目录用 `python -S -m kernsight lab --prune`。全套研究和绘图仍需相应依赖。更新源文件后，用 `python -I -S scripts/lab_pack.py --out <新文件名> --live` 生成新包并检查十种设置下的实机记录。只核对已分发版本用 `python -I -S scripts/lab_pack.py --verify`。

## 担心先后顺序影响耗时，或者需要改阈值

`serial` 逐次随机安排参考版本和待测版本的位置，确认时也随机选择正序或倒序。要在计时后查询不同节省要求和时限，在**执行前**选择 `serial-range` 或 `serial-priority`。

~~~sh
python -I -S kernsight-lab.zip lab --detector serial-range --save timing.json
python -I -S kernsight-lab.zip receipt timing.json --protect returns --radius-bp 500
~~~

第二条命令查询节省要求在 15% 至 25%、各时限为参考时间的 1.45 至 1.55 倍时，是否仍有建议。程序可能因没有告警、试跑失败、确认票数或范围不够等原因返回空结果。正半径要求同一请求同时满足全部比较。见[适用条件](serial.md)、[范围证明](order-range-proof.md)和[操作说明](../examples/lab/README.md)。这项检查只针对本次实验实际走到的各个时刻，不能保证下一台机器或未来流量的性能。

若有一个特别重要的数值，也希望保留对整个区间的查询，可以用同样的执行预算提前指定它。

~~~sh
python -I -S kernsight-lab.zip lab --detector serial-priority --priority-bp 500 --save offer.json
python -I -S kernsight-lab.zip receipt offer.json --protect returns --radius-bp 500 --explain
~~~

`--priority-bp` 只允许在开始时填一次。取值为 1 到 2,000 的整数。它可能在原有范围外再支持这一个关键点及更小半径，也可能没有增益。实验后可换查询半径和步骤组合。改变偏好重新分析会破坏保证。阶段计时、阈值和行为检查共同决定是否给出建议。可读[票数依据](priority-proof.md)和[两轮图像结果](priority-results.md)。[可执行示例](../tests/test_serial_lab.py)在同一组受控响应上展示了原本只覆盖 100 个基点、预选后可覆盖 500 个基点、行为失败则不发出建议的三种情况。

## 快慢请求交替时怎样判断变点

在执行前给 `serial`、`serial-range` 或 `serial-priority` 加上 `--skip-idle`。它保留原来的二值检测器，另开一个窗口，区分“旧版反而慢”和“两个版本都不慢”。两个版本的每次调用仍会记入成本。这个选项适用于没有变更时，给定此前全部观测，当前版本压力超限且严格高于旧版的概率不会超过反向事件的情况。若无法解释这一条件，保留原检测器。

~~~sh
python -I -S kernsight-lab.zip lab --detector serial --skip-idle --save quiet.json
python -I -S kernsight-lab.zip receipt quiet.json --protect returns --explain
~~~

`signed_alarm` 里的位置从第一个配对请求起算，不含 16 次基线执行。`informative_crossing` 是第二个窗口首次达到阈值的位置，`released_at` 是真正发出告警的位置。`binary_precedence` 为真表示原检测器优先触发。`ranking_inputs` 是用于定位的两次观测。譬如第 14 次就积累了足够的正证据，但原检测器一直没有触发，程序会等到第 16 次才发出告警，用第 16 次对应的要求确认修复。见[为什么要等](neutral-proof.md)。读取已有记录时不会更换规则。

### 有条件立即告警

若给定历史后仍符合上述符号概率假设，可把 `--skip-idle` 换为 `--immediate`。在达到阈值的当次请求就发出告警，用可能更严格的条件确认修复。不要在同一次实验里同时设置两者。

~~~sh
python -I -S kernsight-lab.zip lab --detector serial-range --immediate --save early.json
python -I -S kernsight-lab.zip receipt early.json --protect all
~~~

`binary_distance` 表示从此刻起，即使后面每次都观察到正信号，原窗口还差几次才能触发。`confirmation_schedule` 是后续要用的票数要求对应哪个位置。譬如位置 14 触发，距离为 7，就要使用原来位置 16 的确认标准。实际只运行了 14 对，提前报警的风险仍计在第 14 对。[计费方式和独立验证](immediate.md)解释了这一差别。

## 先查一份保存的记录

在仓库根目录运行，建议使用 Python 3.12 虚拟环境。

~~~bash
python -m pip install -e .
kernsight receipt examples/lab/receipt.json --protect none
kernsight receipt examples/lab/receipt.json --protect tax
kernsight receipt examples/lab/receipt.json --protect refunds --radius-bp 500
~~~

一次实际计时的[完整记录](../examples/lab/receipt.json)包含 26 个监控请求、3 个试跑请求、16 个确认请求及额外检查。前 16 个监控请求给出各阶段的基准。第 25、26 个请求的持续超时引发首告警。定位结果按预测可恢复的时间将订单索引排在第一位，退货索引排第二。程序实际执行了 72 次用于决策的任务，完整执行需要 76 次。试跑和正式确认使用不同输入，每个输入内随机排列版本。

|需要单独达标的查询|在这一份记录里可供评审的操作|
|---|---|
|不指定、仅 balances、仅 tax、同时指定 balances 和 tax|仅增加 order_index|
|要求 refunds 或 returns 中至少一个达标，包括全部查询|增加 order_index 和 return_index|

全部 16 种组合都保留总时限和严格节省要求。500 个基点意味着节省要求允许在 15% 至 25% 内取值，时限可在相应基准的 1.45 至 1.55 倍之间变动。回放时会重算首告警、候选、配对输入、执行顺序、跳过的比较、证据范围和功能检查。若给定的要求超出证据范围，返回空建议。程序不执行记录中的代码。重算只能核对内部一致性，无法证明计时来源或输入独立。

## 再用本机重新计时

~~~bash
kernsight lab --protect returns --prune --save runs/my-lab.json
kernsight receipt runs/my-lab.json --protect none
kernsight receipt runs/my-lab.json --protect all
~~~

[示例商店](../kernsight/index_demo.py)生成 82,000 行订单和 6,400 行退款记录。旧版按账户和门店各有一个普通索引。切换后的版本失去这两个索引。可选的修复是建立覆盖查询所需字段的两个新索引。四个串行查询分别汇总余额、按订单取整的税额、退款额和退货数量。独立的 Python 计算检查每个返回值，以及空结果、最小键、最大键和空值。没有插入人为等待。演示在单独的只读数据库副本上临时使用通过的配置，核对额外请求，退出前恢复并关闭所有连接。

- 去掉 `--prune` 后始终跑完候选的确认请求。开启时，下一次请求只运行仍有可能改变结论或否决输出的版本。两种方法在固定观测表上给出同一个结果。改变实际运行顺序会影响读数。
- 使用 `--save` 时指定新文件，防止覆盖上次记录。先重放同一份证据，再考虑重新计时。种子只固定请求和顺序，无法固定耗时。
- `no_alarm` 表示监控期内没有告警，`no_editable_snapshot` 表示告警时没有可试的改动。后者可以来自发布前的噪声。不会试修第二次。
- `no_nominee` 表示试跑没有选中候选，`insufficient_evidence` 表示正式确认未通过，`behavior_rejected` 表示主候选未通过功能检查。以上三种情况都保留当前快照。
- `anchor_only` 只覆盖所有查询都受保护且阈值未变化的情况。`complete` 才能切换时限组合。资源争用、节能模式和 SQL 缓存都会改变结果。
- 演示开发时见过提前告警、无候选和确认失败。展示的成功记录来自将问题改成普通索引丢失后尝试覆盖索引的教学版本。它不代表稳定的成功概率。

## 接入可复放的任务

[实验接口](../kernsight/experiment.py)接受任意多个串行阶段和至少两处可独立修改的位置。每个位置对应一个或多个阶段，不得重叠。没有分配给任何位置的阶段仍计入总时限。只考虑按两次超时的投影贡献排名最高的三处，候选最多两处。实际接入时，提交受信任的本地回调，回调只操作隔离副本。监控历史只会被消费到第一个告警。

~~~python
from kernsight import experiment as ex

layout = ex.Layout(
    ("balances", "tax", "refunds", "returns"),
    (("order_index", ("balances", "tax")),
     ("return_index", ("refunds", "returns"))),
)

# times 是按请求到达顺序产生的四元组，每个值为正整数纳秒。
# execute(ticket, edits) 返回 ex.Measurement(四元组, 比对通过的布尔值)。
# validate(edits) 对同一套额外测试返回 {测试名: 布尔值}。
# available() 在首告警后检查隔离快照上是否存在这些独立改动。
receipt = ex.run(layout, times, execute, validate, available=available,
                 seed=4409, prune=True)
choice = ex.recommend(receipt, ["refunds"], radius_bp=500)
~~~

每个 ticket 只能标识一个独立输入。同一 ticket 在各绑定下的输入内容必须相同，且不共享可变状态。空 edits 表示当前版本。需要实测的调度由控制器决定，执行回调不得从后续决策或评估输入取值。若发生异常或当前版本功能检查失败，应终止试验。回调只提供读数，接口不会替换生产绑定。大规模时按需查询某一组阶段，无需列出所有组合。测试中有一个 500 阶段构造例，验证位集合运算逻辑，不用于估计性能。

[论文的统计口径](deadlines.md)要求冻结目标和候选后，确认阶段的配对请求独立同分布。5% 界只针对该次试验的错误计时主张，不约束返回建议中错误所占比例。功能比对的充分性需要由应用方判断。把验证过的方案应用到不同工作负载或不同调度条件时，应重新评估。

## 为什么必须再改一处

~~~bash
kernsight receipt examples/lab/receipt.json --protect all --explain
kernsight receipt examples/lab/receipt.json --protect tax --explain
~~~

在第一条命令的输出中，任意一个退款或退货查询有时限时都需要两个索引。全部 16 种选择里有 12 种需要两处。使双项必要的最小条件有两种，工具给出其中之一及并列数。若从四条时限全部生效开始，必须同时放弃退款和退货两条才可以仅建订单索引。第二条命令从税额查询出发，说明增加哪一条要求会使第二项也变得必要。

- `smallest_forcing_set` 为空列表时，仅任务总目标就要求两处改动。`minimal_waivers` 列出每种不能再缩小的放宽方式。没有这样的放宽方式时返回空列表。
- `adding_stage` 给出在其他要求不变时，增加该要求会改变建议、会迫使使用两个改动的组合数。每个阶段有八条这样的边。这些是组合计数，没有估计用户选择概率。
- 主方案以外的改动不在判断范围内。只通过原始目标、额外检查失败、超出确认范围等情形不给跨组合解释。工具不自动降低要求。
- [证明与审计](structure.md)解释为什么用 10/13 或 12/16 票确认后，至多两个阶段就能解释一组已确定的双项选择。试跑和独立评估的票数不同，不能把这个结论直接套过去。

## 如果只能回答部分要求

用同一个示例试验[分步确认](ordering.md)。新模式使用完整确认表，不能和 `--prune` 一起开启。

~~~bash
kernsight receipt examples/lab/ordered.json --protect none
kernsight receipt examples/lab/ordered.json --protect returns
kernsight lab --ordered --protect returns --save runs/my-ordered.json
~~~

[保存的实测记录](../examples/lab/ordered.json)里，第一条建议只加订单索引，第二条同时建议加退货索引。两条命令都不执行查询。第三条会在本机重新计时，结果可能变化。

程序先按所有时限试选方案。如果连试跑都没有候选，才在同一批试跑上检查只保留总目标的可行性。它在新输入到来前固定下一步检查哪些要求，遇到没有通过的一组就停。已经开始正式确认的试验不会退回去换候选。额外行为检查也只能撤回建议。

`partial` 表示仅有部分选择通过。结果中的 `covered_stage_sets` 是可以提问的全部集合，里面的空列表代表只要求总目标。若 `includes_all_stages` 为假，不能把方案推广到全阶段。还没有通过完整确认时，不能声称允许数值变化。证据不足会返回空建议。这个模式最多接受八个阶段。

`--ordered` 要在新实验开始前决定。旧记录维持原来的含义。不要对同一批正式测量尝试多种排序再挑结果最好的一种。用新的 API 时，传入 `ex.run(..., ordered=True)`，回放接口不变。

## 首次报警与新旧配对

~~~sh
python -I -S kernsight-lab.zip lab --detector paired --prune --protect returns --save paired.json
python -I -S kernsight-lab.zip receipt paired.json --protect returns --explain
~~~

默认用同一通道连续两次超阈值。可选 three 和 rank，详见[首次报警实验](rank-alarm.md)。
如果保留了可执行的旧版本，paired 会把每个监控输入再交给旧版执行一次，独立随机决定顺序。
它在连续八次达到[配对判据](shadow.md)时停止。计数从 16 次参考请求之后算起。
前 16 个监控请求内触发时，单项需要 28 次确认中的 19 票，双项需要 13 次中的
10 票。再晚的 8 个监控请求分别需要 29 次中的 20 票、14 次中的 11 票。
这个模式支持按证据剪枝，不能和按顺序返回部分答案的 ordered 联用。
一次监控已经给出结果后，不可用后面的观测重新试到满意为止。

在程序里将 detector 设为 paired。前 16 项仍传旧版的时长向量，后面最多 24 项
传入 `ex.Pair(ticket, live, first, second)`。ticket 是非负、未复用的输入编号。
first 和 second 是按实际顺序获得的两个 `ex.Measurement`，各自包含正整数纳秒向量
和明确的正确性标志。live 为 0 或 1，指示哪个位置运行当前版本。任一执行的结果错误就中止这次实验。
回放检查所有决定、投票和执行数能否从已保存记录重建，无法证明原始数据或抽签真实。

这个设计额外约束了过早报警。它要求变更前两个时间位置的联合分布不受本次抽签
影响，并要求筛选后新采集的确认请求独立同分布。如果一个版本总是绑定到更热的缓存，
两个条件都值得怀疑。在每次独立有八成机会观察到异常的简单例子里，连续八票的要求会
漏掉许多变化。详见[精确计算](shadow.md)和[测试用例](../tests/test_shadow.py)。

