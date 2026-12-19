"""End-to-end laptop demonstration on read-only SQL, text and codec workers."""

from __future__ import annotations

import json
import operator
import random
import statistics
from dataclasses import asdict
from functools import partial
from pathlib import Path

from .controller import respond, timed_call
from .jobs import Job, Observation, detect
from .workload import STAGES, ExportService, make_request, patch

CASES = ("single", "double", "audit", "volume")
TITLES = {
    "single": "单组件性能回归",
    "double": "双组件性能回归",
    "audit": "复核时出现补零键",
    "volume": "正常工作量变化",
}
STATES = {
    "insufficient_history": "尚未积累足够历史",
    "kept": "复核通过，保留回退",
    "rolled_back": "复核失败，撤销回退",
    "abstain": "候选未通过，保留原配置",
    "no_alarm": "未触发告警",
    "no_change": "无可回退的版本变化",
}
SETTINGS = (
    ("catalog.key", "render.space", "codec.deflate"),
    ("catalog.key", "render.json", "codec.deflate"),
    ("catalog.top", "render.space", "codec.deflate"),
)


def demonstration(case, seed):
    rng = random.Random(seed)
    if case not in CASES:
        raise ValueError("Unknown example")
    phase = SETTINGS[1 if case == "double" else 2 if case == "volume" else 0]
    fields = ("catalog.key", "render.json", "codec.pack")

    def request(token, audit=False):
        data = make_request(fields, token, size=1, edge=case == "audit" and audit)
        return (data,) * len(STAGES)

    svc = ExportService()
    try:
        workers = (svc.catalog, svc.render, svc.codec)
        before = tuple(partial(fn, config=frozenset()) for fn in workers)
        current = tuple(partial(fn, config=frozenset([name])) for fn, name in zip(workers, phase))
        job = Job(before)
        deploy = rng.randint(20, 28)
        for _ in range(3):
            timed_call(job.live, (1, 1, 1), request(rng.getrandbits(60)))
        samples = []
        for i in range(deploy + 12):
            if i == deploy:
                job.live = current
            counts = (1, 3, 1) if case == "volume" and i >= deploy else (1, 1, 1)
            elapsed, _ = timed_call(job.live, counts, request(rng.getrandbits(60)))
            samples.append(Observation(elapsed, counts))
            if detect(samples):
                break
        decision = respond(
            job, before, job.live, samples, request, operator.eq, seed=rng.getrandbits(60)
        )
        decision.update(
            case=case,
            scenario_seed=seed,
            trace=[asdict(x) for x in samples],
            deployment=deploy,
            settings=list(phase),
            workers=list(STAGES),
        )
        if decision["retained"]:
            original = frozenset(phase)
            remaining = original - {phase[j] for j in decision["retained"]}
            decision["config_diff"] = patch(original, remaining)
        else:
            decision["config_diff"] = ""
        if decision["status"] == "rolled_back" and job.live is not current:
            raise RuntimeError("Rollback did not restore the original local binding")
        return decision
    finally:
        svc.close()


def rejections(r, stage, screen):
    if screen["passes"]:
        return []
    total = screen["total"]
    reason = []
    label = stage + "未通过。"
    if not total["valid"]:
        reason.append("候选与未修改版本的输出不一致")
    if not total["healthy"]:
        reason.append("任务总耗时超过预设上限")
    if not total["improvement"]:
        reason.append("总耗时节省超过 20% 的请求少于 9 组")
    for j, ok in enumerate(screen["healthy"]):
        if not ok:
            d = statistics.median(b["elapsed"][screen["mask"]][j] for b in screen["blocks"])
            reason.append(
                f"{r['workers'][j]} 的中位耗时 {d / 1e6:.4f} 毫秒，高于上限 {r['alarm']['limits'][j] / 1e6:.4f} 毫秒"
            )
    for j, v in zip(screen["slots"], screen["members"], strict=True):
        if not v["valid"] and total["valid"]:
            reason.append(f"移除 {r['settings'][j]} 后输出与对照不符")
        if not v["improvement"]:
            reason.append(f"无法确认单独撤回 {r['settings'][j]} 有足够收益")
    return [label + "。".join(reason) + "。"]


def report(items):
    out = [
        "# 本地回退实验",
        "",
        "这是本机实测的演示。每个请求运行只读数据库查询、文本渲染和编解码。配置仅在进程内生效。下列序号从 0 起算。",
        "",
        "告警使用前 16 次请求估计各组件的单位工作量耗时。连续两次总耗时超限后，系统按可节省时间排序。每个候选使用 10 组随机顺序对照，至少 9 组需节省超过 20% 的耗时。另查各组件的健康上限、逐项删除效果和返回值。",
        "",
    ]
    for r in items:
        out.extend(["## " + TITLES[r["case"]], "", "**" + STATES[r["status"]] + "**", ""])
        a = r["alarm"]
        t = str(a["index"]) if a else "无"
        out.append(
            f"计划切换序号为 {r['deployment']}，首告警序号为 {t}。共观察 {len(r['trace'])} 次请求。"
        )
        if a:
            ranking = " → ".join(r["workers"][j] for j in a["order"]["projection"])
            out.extend(["", f"根因候选顺序为 {ranking}。时间比阈值为 {a['threshold']:.2f} 倍。"])
        if r["probes"]:
            out.extend(
                [
                    "",
                    "| 阶段 | 回退项 | 总耗时胜出 | 中位降幅 | 输出一致 | 全部组件健康 | 逐项胜出 | 结论 |",
                    "|---|---|---:|---:|---|---|---|---|",
                ]
            )
        stages = [(f"初筛 {i + 1}", p) for i, p in enumerate(r["probes"])]
        if r["audit"]:
            stages.append(("独立复核", r["audit"]))
        for stage, s in stages:
            result = s["total"]
            settings = ", ".join(r["settings"][j] for j in s["slots"])
            local = ", ".join(str(m["wins"]) + "/10" for m in s["members"])
            out.append(
                f"| {stage} | {settings} | {result['wins']}/10 | {result['median_gain']:.1%} | "
                f"{'是' if result['valid'] else '否'} | {'是' if all(s['healthy']) else '否'} | {local} | "
                f"{'通过' if s['passes'] else '拒绝'} |"
            )
        for label, screen in stages:
            for message in rejections(r, label, screen):
                out.extend(["", message])
        if r["config_diff"]:
            out.extend(
                ["", "本次保留的配置差异如下。", "", "```diff", r["config_diff"].strip(), "```"]
            )
        if r["audit"] and not r["audit"]["total"]["valid"]:
            out.extend(
                ["", "复核时相同请求在两个版本上产生不同结果。即使耗时下降也必须撤销本次回退。"]
            )
        out.append("")
    out.extend(
        [
            "## 复查",
            "",
            "逐次观测、运行顺序、输入种子、阈值和候选判定保存在同目录的 evidence.json。单次运行受机器负载影响。请勿将演示数值作为论文统计或生产操作建议。",
        ]
    )
    return "\n".join(out) + "\n"


def run(folder: Path, case="all", seed=7331):
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    for i, name in enumerate(CASES):
        if case not in ("all", name):
            continue
        detail = demonstration(name, seed + i)
        entries.append(detail)
        print(f"{TITLES[name]}  {STATES[detail['status']]}")
    if not entries:
        raise ValueError("No selected example")
    (folder / "evidence.json").write_text(
        json.dumps(entries, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (folder / "report.md").write_text(report(entries), encoding="utf-8")
    print(folder / "report.md")
