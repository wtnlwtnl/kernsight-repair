# 原项目两套 15 秒数据的接入

原项目的 [ModelScope 下载位置](https://www.modelscope.cn/datasets/Wuzazaza/kernsight-rca-datasets) 能返回元数据，当前环境没有取得 Clean 和 Robust 的原始文件。以下代码用独立构造的接口样例检查过。两套真实数据的跑分仍需原件。

每个 `output/` 请保留下列文件及原始行序，可各自压缩成一个文件。无需上传账号、令牌、模型权重、旧运行产物或前端。

| 文件 | 必要内容 |
|---|---|
| multiview_metrics_15s.csv.gz | host_id、t_window 与白名单中的原始传感器 |
| model_feature_columns_strict.txt | 每行一列。会再次拒绝标签、事件、身份、分割和 z 分数列 |
| root_metric_feature_map.csv | root_metric、primary_clean_feature，可选 alternate_clean_features |
| row_split_v3_native.csv | 从 0 开始的 row_id、native_split、usable_for_first_module_train |
| event_split_v3_native.csv | host_id、event_id、start_time、end_time、native_split、strict_event_usable、root_metric |
| event_catalog.csv | 仅当事件划分表没有 root_metric 才需要，按 event_id 连接 |

在仓库根目录，使用自己的下载位置运行

```bash
python -m kernsight native --data "data/KernSight-Clean/output" --out runs/clean
python -m kernsight native --data "data/KernSight-Robust/output" --out runs/robust
```

按主机、划分和连续时间段分别计算历史。只有训练标记有效的 native_train 行用于拟合。native_val 只选告警阈值，native_test 和 v3_mixed_holdout_stress 各自计分。所有候选必须在查看测试标签前由静态映射定义。使用共同的传感器分组特征和 DejaVu 的分类器，另报告逐点、持续性和窗口扫描基线。候选分数打平时按均匀打破平局的期望计分，展示文件保留并列数量。

`native.json` 提供列清单、未映射根因、划分大小、各方法结果。 `alarms.jsonl` 只写告警时刻、主机和候选，不写测试真值。输入事件应以秒为单位、同一主机事件互不重叠。划分有误、训练目标缺失或事件无样本时会停止并报告。若真实格式有出入，应对照上游数据生成脚本修正适配，避免过滤失败事件后重报结果。

上述数据用于检测和根因定位。验证修复还需要相同输入下的旧版本和候选版本、预先声明的正确性检查、健康上限和独立复核批次。
