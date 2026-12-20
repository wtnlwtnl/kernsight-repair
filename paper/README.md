# 英文研究稿

**[阅读 PDF](main.pdf)** · [LaTeX 源文件](main.tex) · [参考文献](refs.bib)

面向 [ICSME 2027 Research Papers](https://conf.researchr.org/track/icsme-2027/icsme-2027-papers) 准备。《Which Deadlines Require a Second Rollback?》研究总耗时达标时，哪些步骤的时限仍要求撤回第二项改动。正文包括变点告警、定位与干预、成本界和实测反例。材料尚待作者审阅，未投稿。请勿在双匿名期内公开投稿标题或这个私人仓库。

## 生成

安装 Python 3.12、仓库固定依赖、带有 pdflatex 和 BibTeX 的 TeX Live，以及含 pdfinfo 和 pdftotext 的 Poppler。在项目根目录运行

```bash
python -m pip install -r requirements/research.txt
python -m pip install --no-deps -e .
python paper/build.py
```

脚本第一次从 CTAN 下载 IEEEtran.cls 与 IEEEtran.bst，只有 SHA-256 校验通过才会使用。二者和中间文件均在 paper/build/。离线重建时可将同样的两个文件预先放入该目录。用于出图的全部数据均在 results/。使用 --proof 只在中间目录生成校样。表内数值由 [rows.py](rows.py) 读取存档，[案例与决策过程](rollbacks.py)、[时限格图](policies.py)和[实验对照图](outcomes.py)均导出为带文本的矢量图。构建时检查正文末页标签、总页数、纸张、交叉引用和内容越界。修改实验结果时，需要逐项审阅正文的数字和分析。

## 投稿前

- 征稿页规定双匿名、英文 IEEE 双栏，正文含附录至多 10 页，另可有 2 页仅放参考文献。不要手工压缩版面。投稿系统开放后以正式页面为准。
- 投稿前由作者独立复查数据、实验和论证，核对当届投稿要求、署名、参赛或项目协议、原创性和相关工作引用。
- [开放科学要求](https://conf.researchr.org/attending/icsme-2027/open-science-policy)允许解释无法公开的原因。原项目未找到覆盖整个运行时代码的许可证，见 [来源说明](../UPSTREAM.md)。当前只在指定的私有仓库保存。公开前应核验各来源许可，另行准备去身份的独立复现实验包。
- 本文的受限修复是候选回退、试运行、功能检查和独立复核。没有将生产修复、无条件安全或录用概率作为实验结果。

## 交互实验

[第二次回退的条件](deadlines.html) 展示主文图 1 至 3 的实际例子及另一个案例。下载后打开，用三个复选框切换步骤时限，用滑块改变保证范围，查看每条声明得到的票数，区分确认和评估。离线中英双语，无需上传数据。见[命令行用法](../docs/deadline-cli.md)。

![更改时限后检查是否还需要第二项改动](deadlines-preview.png)


[配置组合实验](explorer.html) 随附英文和中文。GitHub 代码页只显示源文件，使用 Download raw file 下载为 HTML 文件，在本地浏览器打开即可，无需服务器。点击图中顶点或条形，调整相对降幅和绝对上限，逐格检查原始耗时。右下表可横向滚动，支持导出当前条件下的 104 个读数。

![三个开关与八个组合的联动图](explorer-preview.png)

数据来自 [ICSE 2023 的公开测量表](https://doi.org/10.5281/zenodo.7504284)，改编数据仍适用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。三个例子分别演示逐项删减遗漏的更小集合、边际条件和联合条件的差异、整版回退失败时可行的局部回退。数据处理、样本量与局限见[工作负载研究](../docs/workloads.md)。在根目录运行 `python paper/cubes.py --verify` 可核对全部示例和网页，去掉 `--verify` 重新生成。
