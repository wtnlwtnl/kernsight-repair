"""Build a local reading guide to the figures. Every dynamic value comes from a CSV."""

from __future__ import annotations

import csv
import json
from html import escape
from pathlib import Path

from redraw import CHARTS, SERIES

HERE = Path(__file__).resolve().parent

CAPTIONS = [
    (
        "总耗时恢复后，C 还需要回退吗？",
        (
            "只回退 A，20 个新请求里有 19 个达到节省比例和总时限。再检查各阶段，达标数变成 0。"
            "同时回退 A 和 C 能让其中 19 个满足全部要求。这里的三个例程取自历史代码，发布组合由实验构造。"
        ),
        ["逐请求耗时"],
    ),
    (
        "一次尖峰和持续回归有何区别？",
        (
            "第 18 个请求里 C 出现尖峰。第 26 个请求才切换版本，下一次请求触发连续超限告警。"
            "三个新请求用来选方案，随后 13 个请求检验它。若只保护 C，单独回退 C 恰好有 10 次有效超时，达到排除门槛。"
        ),
        ["告警时间线", "试跑", "确认票数"],
    ),
    (
        "一个开关能回答所有问题吗？",
        (
            "换一个发布，只保护 A 时回退 A，只保护 C 时回退 C，两者都保护时要一起回退。"
            "三种答案无法靠只查看一个阶段的开关表示。右侧五个计数条件足以检查八种要求。"
        ),
        ["八种选择", "五项检验"],
    ),
    (
        "改变时限，之前的建议还有效吗？",
        (
            "左图分别撤掉和加上阶段时限，复查原来的选择。首轮中，撤掉限制后有 66 个双项回退只需保留一项。"
            "右图在每个发布里固定建议，检查它能覆盖多大的要求范围。每一轮都复用相同的八个例程。"
        ),
        ["改动要求", "全部半径"],
    ),
    (
        "第一条告警能带来多少有用的修复？",
        (
            "每行包含 336 次发布，同一阶段连续两次超限是默认规则。贝叶斯方法在首轮得到 166 个受支持的完整方案，"
            "默认规则得到 156 个。右侧第二个数字还计入只能回答初始要求的情况。提前报警会用掉唯一一次机会。"
        ),
        ["告警与后续结果"],
    ),
    (
        "多测一些版本，会改变判断吗？",
        (
            "固定 SQLite 的修复和工作量。Sakila 上，每次切换版本前从处理一个输入改成八个，与专用测量的判定分歧由 121 次降到 43 次。"
            "两次专用测量也有 42 次分歧。图中统计的是一致程度，专用测量本身也会波动。"
        ),
        ["三个时段", "切换频率"],
    ),
    (
        "观察到的差距有多大把握？",
        (
            "120 次图像任务中，按要求选择比固定回退多支持 18 次，差 15 个百分点。相对单阶段开关多支持 5 次，"
            "95% 区间从 −3.75 到 12.08 个百分点，仍包含零。下两行衡量分组运行带来的一致率变化。"
        ),
        ["差值与区间"],
    ),
    (
        "提速足够大，就能交付吗？",
        (
            "在 Chainer 中只加 E 索引，总时长中位数从 702.3 秒降到 118.9 秒，但收集阶段仍然太慢。"
            "一起加上 D 后，五次都达到全部要求。此处只执行了收集、准备和清理，没有执行测试主体。五次观测适合展示现象。"
        ),
        ["独立运行"],
    ),
    (
        "试验结束再挑要求，会低估误判风险吗？",
        (
            "先固定一个半径，13 次中有 11 次通过就作结论，在这个随机顺序模型下最多会错 106 条路径。"
            "如果根据观察结果挑能通过的最大半径，同样的票数规则可能错 1,093 条。"
            "图中是为证明这个界构造的例子。实际运行时每次只能看见一种顺序的结果。"
        ),
        ["逐次结果", "所有半径", "路径计数"],
    ),
]
PATH_PANEL = """
<section class="panel" id="path-panel" aria-labelledby="path-title">
<h3 id="path-title">试一试　改变 13 次随机选择中的任意一次</h3>
<p>每次执行前先有两种可能的结果。高表示抽到了支持范围更宽的一面，低表示另一面，相同结果按预定规则区分。
本例允许后面的测量条件随之前的选择变化。切换一面后，我们从头计算后续全部结果。</p>
<div id="faces" role="group" aria-label="十三次选择"></div>
<div class="controls">
<label for="level">检查半径</label>
<input id="level" type="range" min="0" max="714" step="1" value="282">
<output id="point" for="level"></output>
<button id="largest" type="button">找最大通过值</button>
<button id="startover" type="button">重置例子</button>
</div>
<div id="tallies">
<div><span>实际顺序达标</span><strong id="seen"></strong></div>
<div><span>另一顺序达标</span><strong id="unseen"></strong></div>
<div><span>两种顺序合计</span><strong id="both"></strong></div>
</div>
<p id="judgment" aria-live="polite"></p>
<p>13 次抽签共 8,192 条等可能的路径。这里用完整的假设结果检查判断是否正确。实测中不知道另一面的票数，
也不能按喜好重抽。论文通过提高搜索范围所需的票数来控制误判。</p>
</section>
"""

CONTROL = """
<section class="panel" aria-labelledby="plot-title">
<h3 id="plot-title">试一试　要求可变时，还能支持多少个完整方案？</h3>
<p>每格的分母都是 336。与右图一样，从零开始要求能回答所有阶段时限组合。两种固定方案分别按原先的全阶段要求和仅总时限要求选定，一旦选定就不再切换。</p>
<div class="controls">
<label for="radius">变化幅度</label>
<input id="radius" type="range" min="0" max="2000" step="1" value="500">
<output id="value" for="radius">± 5.00 个百分点</output>
<button type="button" data-radius="0">初始数值</button>
<button type="button" data-radius="500">± 5</button>
<button type="button" data-radius="2000">± 20</button>
</div>
<p id="limits"></p>
<div class="scroll" tabindex="0" role="region" aria-label="不同半径下的支持数">
<table><thead><tr><th>发布组合</th><th>固定 <span>全阶段</span></th><th>固定 <span>仅作业</span></th><th>按要求<span>选择</span></th></tr></thead>
<tbody aria-live="polite" id="values">@@starting@@</tbody></table></div>
</section>
"""


def read(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def controls(folder):
    curves = []
    initial = []
    data = read(folder / "f4b_radius.csv")
    for name, cn in zip(SERIES, ("首轮", "重复", "每阶段一次"), strict=True):
        cells = []
        for policy in ("local", "job", "rule"):
            selected = [
                d
                for d in data
                if d["series"] == name and d["policy"] == policy and d["level"] != "0"
            ]
            if [int(d["level"]) for d in selected] != list(range(1, 2002)):
                raise ValueError("Missing data for the interactive chart")
            seq = [int(d["supported"]) for d in selected]
            cells.append(f"<td>{seq[500]}</td>")
            curves.append(seq)
        initial.append(f'<tr><th scope="row">{cn}</th>{"".join(cells)}</tr>')
    return CONTROL.replace("@@starting@@", "".join(initial)), json.dumps(
        curves, separators=(",", ":")
    )


def table(folder, i):
    data = read(folder / ("t1_rules.csv" if i == 1 else "t2_methods.csv"))
    if i == 1:
        names = ["试验", "次数", "固定", "开关", "规则", "规则 ± 5"]
        length = 4
    else:
        names = ["方法", "全部·首轮", "重复", "一次", "作业·首轮", "重复", "一次"]
        length = 6
    result = [
        f'<div class="scroll" tabindex="0" role="region" aria-label="表 {i}"><table><thead><tr>',
        "".join(f'<th scope="col">{h}</th>' for h in names),
        "</tr></thead><tbody>",
    ]
    for j in range(0, len(data), length):
        chunk = data[j : j + length]
        row = chunk[0]
        name = escape(row["series" if i == 1 else "method"])
        result.append(f'<tr><th scope="row" lang="en">{name}</th>')
        if i == 1:
            result.append(f"<td>{int(row['trials'])}</td>")
        for r in chunk:
            v = f"{int(r['supported'])}/{int(r['issued'])}" if r["issued"] else "—"
            result.append(f"<td>{v}</td>")
        result.append("</tr>")
    return "".join(result) + "</tbody></table></div>"


def make(folder):
    control, curves = controls(folder)
    links, panels = [], []
    for i, (name, (title, desc, labels)) in enumerate(zip(CHARTS, CAPTIONS, strict=True), 1):
        links.append(f'<a href="#fig{i}">图 {i}</a>')
        files = sorted(folder.glob(f"f{i}*.csv"))
        if len(files) != len(labels):
            raise ValueError(f"Missing data for {name}")
        links_csv = "".join(
            f'<a download href="charts/{p.name}">{label} · CSV</a>'
            for p, label in zip(files, labels, strict=True)
        )
        small = i in (1, 5, 7, 8)
        css = "layout" if small else ""
        style = "" if small else "wide"
        panels.append(f"""
<article id="fig{i}">
<div class="{css}">
<div><div class="tag">图 {i:02d}</div>
<h2>{title}</h2><p>{desc}</p></div>
<figure class="{style}">
<a href="charts/{name}.svg" aria-label="单独打开图 {i}">
<img src="charts/{name}.svg" alt="{title}"></a>
</figure>
</div>
{control if i == 4 else PATH_PANEL if i == 9 else ""}
<div class="files">
<a download href="charts/{name}.pdf">论文原图 · PDF</a>
<a download href="charts/{name}.svg">矢量原图 · SVG</a>
{links_csv}</div></article>""")
    links.append('<a href="#tables">表 I 与 II</a>')
    page = (HERE / "gallery.template.html").read_text(encoding="utf8")
    for key, value in {
        "curves": curves,
        "charts": "\n".join(panels),
        "nav": "".join(links),
        "t1": table(folder, 1),
        "t2": table(folder, 2),
    }.items():
        if page.count(f"@@{key}@@") != 1:
            raise ValueError(f"Unexpected placeholder {key}")
        page = page.replace(f"@@{key}@@", value)
    return page.encode("utf8")
