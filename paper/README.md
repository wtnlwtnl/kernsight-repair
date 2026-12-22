# 历史英文研究稿

> 本目录保留早期的回退研究。当前准备投稿的是 [Rust 研究分支的英文论文](../rollups/manuscript/article.pdf)。[查看中文说明](../rollups/README.md)。

**[主文](main.pdf)** · **[补充材料](supplement.pdf)** · [可编辑 LaTeX 包](editable.zip) · [主文图册和 CSV](figures.zip) · [主文源码](main.tex) · [补充材料源码](supplement.tex) · [参考文献](refs.bib) · [离线复核包](recount.zip)

面向 [ICSME 2027 Research Papers](https://conf.researchr.org/track/icsme-2027/icsme-2027-papers) 准备。《Which Deadlines Require a Second Rollback?》研究总耗时达标时，哪些步骤的时限仍要求撤回第二项改动。正文包括变点告警、定位与干预、成本界和实测反例。材料尚待作者审阅，未投稿。当前仓库用于征求意见，含作者账号和提交历史。请勿将本页作为双匿名评审入口。

## 怎么读

- 第一页和图 1 至 3 展示一个真实计时的组合发布和完整决策。用[网页例子](deadlines.html)可逐个切换约束。主文按 IEEE 双栏排版，9 幅图、2 张表，正文在第 10 页结束。共 74 条参考文献，第 11、12 页只有参考文献。
- 主文两张表与复核包统一写作“复测支持数 / 发出数”。0/0 表示未发出建议。表 I 检查所有时限组合，Images 为固定记录回放，Executed 为随机分配运行顺序的实测。表 II 检查一组指定的要求。
- [补充材料](supplement.pdf)按问题组织，目录可以点击，每节一页。S1 至 S9 给出实例与推导，S10 至 S19 比较策略、告警与定位，S20 至 S34 检查试验调度、行为及统计假设。S35 至 S46 检查项目中的时限修改、使用者选择、MongoDB 分诊、随机顺序区间、PROJ 的实测、32 个下游包和阈值敏感性。S47 至 S58 追查计时配对、SQLite、原项目与解释器修复。S59 至 S68 从首次告警一直核查到可选择的时限。S69 对照提交说明与真实时限编辑，S70 区分提速、总时限与局部时限，S71 给出无需等待的告警规则。S72 检查小任务打断观测时有多少修复会漏报。S73 至 S74 把单次发布的保证和事先固定一批发布的错误占比分开。
- 此次完成的补充页中，S75 至 S76 讨论单阶段开关何时足够，S77 至 S79 检查二值信号与首次报警，S80 至 S81 比较索引校准和一次 C++ 优化拆分，S82 至 S83 讨论只保留计数的条件。全册 85 页，PDF 第 1、2 页为导读和目录，S*n* 在 PDF 第 *n* + 2 页。S80 是较早的校准实验，后来的[固定调用量配对实验](../docs/retained-index.md)单独归档。主文保持上一次定稿时的范围。
- 补充材料是一份独立的复现实验材料，不计入主文。投稿时应按当届开放科学规则单独提供。
- [中文研究定位](../docs/positioning.md)列出具体改进和证据边界。精确的离线计数可以用标准库[复核](recount.md)。全量实验复算和重新测量见[分层指南](../docs/reproduce.md)。

## 单独查图和改图

[图册压缩包](figures.zip)完整解压后用浏览器打开 `index.html`。每幅图有中文解读、矢量图和表格数据。图 4 可以调节范围。图 9 可逐条检查 8,192 种执行顺序以及 715 个待选阈值。用 `charts/` 里的 PDF 可直接排版，用 SVG 可放大查看。表 I 和表 II 中的计数已拆成单独的两列。18 份 CSV 的 19,228 行含同一观察在不同要求下的结果，不能当作样本量。详细字段、单位、输入层次和重画命令见[图册说明](figures.md)。

更新论文图表后，先生成可编辑包。用 `python -I paper/figure_pack.py --out <新文件名>` 在空目录按白名单重新绘制。脚本会核对九张 PDF 和两份表格与可编辑包完全相同。默认文件名是 `paper/figures.zip`，附加 `--verify` 可核对全部内容。运行 `python paper/check_gallery.py` 可用可选的 Playwright 和 Chromium 在禁用网络的条件下检查两种屏宽、文件链接、键盘和滑块数值。

## 直接改稿

下载 [editable.zip](editable.zip)。可以导入支持完整 TeX Live 的编辑器，也可以解压到本地。保留文件在同一层目录。选择 pdfLaTeX，主文件选 `main.tex` 或 `supplement.tex`。主文用 BibTeX。模板与参考文献样式使用 TeX Live 里的 IEEEtran。包内已经包括矢量图和表格，无需运行实验。详见[包内说明](editable.md)。

在根目录按下一节生成论文后，可以运行 `python -I -S paper/editable_pack.py --visual`。脚本会另起空目录，从导出的文件编译两篇文档，用 Poppler 比对每页文字和 96 dpi 渲染。附加 `--verify` 只检查现有包。另需安装 latexmk。

## 生成

安装 Python 3.12、仓库固定依赖、带有 pdflatex 和 BibTeX 的 TeX Live，以及含 pdfinfo 和 pdftotext 的 Poppler。在项目根目录运行

```bash
python -m pip install -r requirements/research.txt
python -m pip install --no-deps -e .
python paper/build.py
```

脚本第一次从 CTAN 下载 IEEEtran.cls 与 IEEEtran.bst，只有 SHA-256 校验通过才会使用。二者和中间文件均在 paper/build/。离线重建时可将同样的两个文件预先放入该目录。用于出图的全部数据均在 results/。默认构建两份 PDF。可用 `--only main` 或 `--only supplement` 单独构建，用 `--proof` 只在中间目录生成校样，用 `--offline` 禁止下载。表内数值由 [rows.py](rows.py) 读取存档，[案例与决策过程](rollbacks.py)、[时限格图](policies.py)和[实验对照图](outcomes.py)均导出为带文本的矢量图。补充图表由 [corroboration.py](corroboration.py) 与 [transfer.py](transfer.py) 生成。构建时检查正文末页标签、总页数、纸张、交叉引用和内容越界。修改实验结果时，需要逐项审阅正文的数字和分析。

## 投稿前

- 征稿页规定双匿名、英文 IEEE 双栏，正文含附录至多 10 页，另可有 2 页仅放参考文献。不要手工压缩版面。投稿系统开放后以正式页面为准。
- 投稿前由作者独立复查数据、实验和论证，核对当届投稿要求、署名、参赛或项目协议、原创性和相关工作引用。
- [开放科学要求](https://conf.researchr.org/attending/icsme-2027/open-science-policy)允许解释无法公开的原因。原项目未找到覆盖整个运行时代码的许可证，见 [来源说明](../UPSTREAM.md)。本仓库目前开放查阅。仍须核验各来源分发许可，并另行准备去身份的独立复现实验包。
- 本文的受限修复是候选回退、试运行、功能检查和独立复核。没有将生产修复、无条件安全或录用概率作为实验结果。

## 交互实验

[第二次回退的条件](deadlines.html) 展示主文图 1 至 3 的实际例子及另一个案例。下载后打开，用三个复选框切换步骤时限，用滑块改变保证范围，查看每条声明得到的票数，区分确认和评估。离线中英双语，无需上传数据。见[命令行用法](../docs/deadline-cli.md)。

![更改时限后检查是否还需要第二项改动](deadlines-preview.png)


[配置组合实验](explorer.html) 随附英文和中文。GitHub 代码页只显示源文件，使用 Download raw file 下载为 HTML 文件，在本地浏览器打开即可，无需服务器。点击图中顶点或条形，调整相对降幅和绝对上限，逐格检查原始耗时。右下表可横向滚动，支持导出当前条件下的 104 个读数。

![三个开关与八个组合的联动图](explorer-preview.png)

数据来自 [ICSE 2023 的公开测量表](https://doi.org/10.5281/zenodo.7504284)，改编数据仍适用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。三个例子分别演示逐项删减遗漏的更小集合、边际条件和联合条件的差异、整版回退失败时可行的局部回退。数据处理、样本量与局限见[工作负载研究](../docs/workloads.md)。在根目录运行 `python paper/cubes.py --verify` 可核对全部示例和网页，去掉 `--verify` 重新生成。
