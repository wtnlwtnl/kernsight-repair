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
