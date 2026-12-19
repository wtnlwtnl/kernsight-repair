# 在自己的机器上复查一次修复

Python 3.12 下安装后运行。下列两个命令只读文件，输出 JSON 到标准输出。演示不需要下载原始数据、运行别人的程序、联网或获得管理员权限。

~~~bash
python -m pip install -e .
kernsight range --history examples/range/history.csv
kernsight range --history examples/range/history.csv --blocks examples/range/blocks.csv
kernsight range --history examples/range/history.csv --blocks examples/range/blocks.csv --checks examples/range/read.csv
kernsight range --history examples/range/history.csv --blocks examples/range/blocks.csv --checks examples/range/write.csv
~~~

也可以用项目原来的入口，把上面的 `kernsight` 换成 `python run_kernsight_rca.py --research`。

## 实例 51

这段记录来自[第一次混合发布实验](mixed.md)中编号 51 的实际计时。三个阶段依次做表格去重、转换结构化数组、统计分组内不同值。每个阶段的开关都能独立切回旧实现。案例在实验后挑选，用于说明流程。最后的两份功能检查是事后补做的调用方测试，未参与选择，也未改动原实验的计分。

1. 首次报警发生在第 27 个请求。按两个相邻请求中持续超出的时间对修复目标的贡献排序，顺序是 C、B、A。即便 C 排第一，也还不能据此回滚。
2. 先用 3 个请求比较当前版本和全部单项、双项切换。BC 入选，之后只检验 BC。13 个新请求中 BC 有 10 次达标，B 与 C 各自有 10 次结果有效且未达标。后两项都提前取得足够证据，省去 6 次执行。计时需要 67 次执行，完整方案为 73 次。
3. 要求时间节省严格超过 20%，总时间和各阶段时间均至多为各自基准的 1.5 倍。证据还支持指定范围内的任意目标，允许各阶段的额外上限任选或取消。最低节省要求可从 8.97% 变到 31.03%，各时间上限的系数可独立从 1.3897 变到 1.6103。这不是耗时的预测区间。边界外未得到结论。
4. 对只读调用方，四个检查都通过，状态为 `review_candidate`。对依赖写入隔离的调用方，再要求写入输出不改变输入。切换 B 后，NumPy 在有规律的字段间距下可以返回视图。给输出的第一个元素赋值 −3 后，输入从 0 变成 −3，状态为 `behavior_loss`。返回视图符合此版库的[文档约定](https://numpy.org/doc/stable/user/basics.rec.html#numpy.lib.recfunctions.structured_to_unstructured)。有写入隔离需求时要显式拷贝，并重新计时。前面的结果不能转用到另一个实现。

## 换成自己的数据

适用对象是有 2 个或 3 个串行阶段的短作业。每个阶段对应一种可逆处置，可以组合执行。使用 2 个阶段时加 `--slots 2` 并删掉 C 对应的列。所有文件使用 UTF-8，保留表头，按执行顺序追加，见[样例目录](../examples/range/)。不要在生产环境回放有外部写入的请求。

|文件|输入要求|
|---|---|
|history.csv|每行一个请求。编号严格递增，先列各阶段调用次数，再列对应总耗时。正整数，时间单位为纳秒。启动时的前 16 个健康观测用于估计单位调用时间，随后最多观察 64 个请求。|
|blocks.csv|每行一个版本的一次执行。同一个新请求要在相同输入上跑完本轮要求的所有版本，每个版本一次。按实际执行顺序排列，各请求的行连续，编号在本文件内唯一。阶段耗时之后的 same_result 为结果一致的标志，1 表示一致，0 表示不一致。current 必须有效。|
|检查文件|每行一个已通过的当前版本检查和入选方案在同一检查上的结果。check 唯一，arm 与入选方案一致，最后两列为 0 或 1。|

先只提供历史数据。默认从局部及整体上限出发，若事先只要求整体上限，添加 `--job-only`。把返回的 plan_sha256 保存下来，在随后每次调用中用 `--pin` 传入。它能发现首个报警之前的历史或目标被改动，无法证明请求独立，也不能防止人为篡改后续计时。历史超过报警点的部分不参与选择。

每次为 next_arms 里的所有版本准备一个新请求。调用次数和负载分布固定，独立重建输入并随机排列版本执行顺序。在本机隔离副本完成测量，将完整一组追加到 blocks.csv，重新运行命令。工具会拒绝错行、缺少对照、额外版本、重复请求和越过停止点的观测。next_arms 为空时停止。若状态为 needs_checks，在独立副本复核预先选择的功能检查。出现否决时保留当前实现。更换候选或工作负载需要新设计，不能反复尝试直到通过。

这个接口不会修改运行中的服务。单次触发的统计保证以确认请求独立同分布等[假设](ranges.md)为前提。排序提供待干预的怀疑对象。通过试验说明这组动作有证据达到时限，且每个非空真子集都有正面证据达不到。不能推出唯一根因、全局最优修复或程序语义等价。

## 查看源码改动

已有前后版本和性能剖面时，可以运行通用的 `propose`。两个剖面使用相同工作量，文件名相对各自源码目录。

~~~bash
python examples/preview/capture_example.py
kernsight propose --previous examples/preview/previous --before runs/preview/previous.json --current examples/preview/current --after runs/preview/current.json
~~~

针对研究中的几个具体历史版本，`preview` 只对已核对过的文件内容构造差异。指定对应历史源码的根目录。JSON 给出参考提交、文件哈希、已知限制和统一格式的 diff。相同文件可能出现在多个提交，工具只核对目标文件。源码不匹配时会拒绝操作。该命令不会导入目标项目，不会应用补丁也不会替你执行测试。

~~~bash
kernsight preview pytest-both --source /path/to/pytest
kernsight preview sympy-cache --source /path/to/sympy
~~~

|参考提交|预览名称|已知限制和实验|
|---|---|---|
|Django 9a9620d|django-leaf、django-pairs、django-combined|[选项规整](forms.md)的首轮时限未通过|
|SymPy 1c658e0|sympy-cache|[局部缓存](fixes.md)在维护者新增测试上超时|
|SymPy de62108|sympy-nonzero|[非零判断](fixes.md)未通过新增断言|
|pytest 0f918b1、0d9e27a|pytest-rename|[自动 fixture 的命名](fixtures.md)可被插件看到|
|同上|pytest-names、pytest-definitions、pytest-both|[按前缀查找](fixture-index.md)依赖注册记录的更新方式|

## 复核样例来源

~~~bash
python scripts/range_example.py --verify
# 可选，仅限审查过的固定源码和隔离环境
python scripts/replay_functions.py --fetch --check-only --data data/gso
python scripts/range_example.py --verify --probe data/gso
~~~

第一行从归档完整计时记录重新抽取实际需要的 67 行，核验示例与独立保存的功能检查。最后一行还会执行三组固定的历史函数体，重做调用方检查。详见[版本和依赖](function-replay.md)。
