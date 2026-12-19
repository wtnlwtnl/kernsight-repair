"""A private six-process report application with blocking or overlapping calls.

Each child receives commands exclusively through a Python multiprocessing
pipe created by the parent. There is no listener, service credential or public
address. Only built-in report implementations can be selected.
"""

from __future__ import annotations

import multiprocessing
import time
from collections.abc import Sequence

from . import pipelines as pl

SIZE = len(pl.FAMILIES)
LAYOUTS = {
    "chain": ((1,), (2,), (3,), (4,), (5,), ()),
    "tree": ((1, 2), (3, 4), (5,), (), (), ()),
}
TIMEOUT = 60


def receive(channel):
    if not channel.poll(TIMEOUT):
        raise TimeoutError("Report process timed out")
    return channel.recv()


def scatter(children, message):
    for channel in children:
        channel.send(message)
    return [receive(channel) for channel in children]


def section(index, children, functions, payload):
    """Send all downstream requests before waiting for the first completion."""
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    _, result = pl.execute(functions, (1, 1), payload)
    openings = []
    for child in children:
        openings.append(time.perf_counter_ns() - start)
        child.send(("call", None))
    rows = []
    intervals = []
    for channel, begin in zip(children, openings, strict=True):
        values = receive(channel)
        intervals.append((begin, time.perf_counter_ns() - start))
        rows.extend(values)
    used = time.process_time_ns() - cpu
    wall = time.perf_counter_ns() - start
    return [(index, (wall, used, intervals), result), *rows]


def worker(index, inbound, children):
    functions = None
    payload = None
    family = None
    try:
        while True:
            command, argument = inbound.recv()
            if command == "stop":
                scatter(children, (command, argument))
                inbound.send(True)
                return
            if command == "bind":
                assignments, states = argument
                new = assignments[index]
                if new != family:
                    payload = None
                family = new
                bit = (1 << index) & states
                functions = pl.implementations(family, 3 if bit else 0)
                status = scatter(children, (command, argument))
                inbound.send(bit + sum(status))
            elif command == "prepare":
                if family is None:
                    raise RuntimeError("Bind the six workers first")
                seed, regime, edge = argument
                for c in children:
                    c.send((command, argument))
                payload = pl.request(family, regime, seed * SIZE + index, edge=edge)
                inbound.send(1 + sum(receive(c) for c in children))
            elif command == "call":
                if functions is None or payload is None:
                    raise RuntimeError("Missing implementation or input")
                inbound.send(section(index, children, functions, payload))
            else:
                raise ValueError("Unknown local command")
    except EOFError:
        return
    finally:
        inbound.close()
        for child in children:
            child.close()


class Cluster:
    """Caller owns all processes. Supports only a single request at a time."""

    def __init__(self, layout):
        self.edges = LAYOUTS[layout]
        self.processes = []
        self.root = None
        self.assignment = None

    def __enter__(self):
        if self.processes or self.root is not None:
            raise RuntimeError("Already active")
        ctx = multiprocessing.get_context("spawn")
        pipes = [ctx.Pipe() for _ in range(SIZE)]
        self.root = pipes[0][0]
        try:
            for i in reversed(range(SIZE)):
                send = [pipes[j][0] for j in self.edges[i]]
                process = ctx.Process(
                    target=worker, args=(i, pipes[i][1], send), name=f"report-{i}", daemon=True
                )
                process.start()
                self.processes.append(process)
        except BaseException:
            self.close(abort=True)
            raise
        finally:
            for pair in pipes:
                for channel in pair:
                    if channel is not self.root:
                        channel.close()
        return self

    def _ask(self, kind, arg=None):
        if not self.root:
            raise RuntimeError("Use a cluster context")
        self.root.send((kind, arg))
        return receive(self.root)

    def bind(self, assignment: Sequence[str], mask: int):
        """Every worker must acknowledge its version before timing."""
        if (
            len(assignment) != SIZE
            or set(assignment) != set(pl.FAMILIES)
            or type(mask) is not int
            or not 0 <= mask < (1 << SIZE)
        ):
            raise ValueError("Bad report configuration")
        state = (tuple(assignment), mask)
        if self._ask("bind", state) != mask:
            raise RuntimeError("Worker activation failed")
        self.assignment = state

    def prepare(self, seed, regime, edge):
        if (
            self.assignment is None
            or type(seed) is not int
            or seed < 0
            or regime not in pl.REGIMES
            or type(edge) is not bool
        ):
            raise ValueError("Bad report request")
        if self._ask("prepare", (seed, regime, edge)) != SIZE:
            raise RuntimeError("Input preparation incomplete")

    def call(self):
        rows = sorted(self._ask("call"), key=lambda r: r[0])
        if [i for i, _, _ in rows] != list(range(SIZE)):
            raise RuntimeError("An incomplete report cannot enter the study")
        return [span for _, span, _ in rows], tuple(value for _, _, value in rows)

    def close(self, abort=False):
        try:
            if self.root and not abort:
                self._ask("stop")
        finally:
            if self.root:
                self.root.close()
                self.root = None
            for child in self.processes:
                if abort and child.is_alive():
                    child.terminate()
                child.join(timeout=3)
                if child.is_alive():
                    child.kill()
                    child.join()
                child.close()
            self.processes.clear()
            self.assignment = None

    def __exit__(self, kind, *unused):
        self.close(abort=kind is not None)
