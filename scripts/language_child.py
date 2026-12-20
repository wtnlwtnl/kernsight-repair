"""One bounded two-stage request. Must run unchanged on CPython 3.8.0a0 and 3.11."""

import hashlib
import io
import json
import resource
import sys
import time
import timeit

MEMBER = 16 << 20
STREAM = 300 << 20
BLOCK = 65536
REPETITIONS = 1000000
CHECK = (-1024, -1, 0, 1, 2, 9, 1024)


def fingerprint(rows):
    payload = json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def arithmetic(typed):
    import ctypes

    f = ctypes.CDLL("/build/increment.so").int_foo_int
    if typed:
        f.argtypes = (ctypes.c_int,)
        f.restype = ctypes.c_int
    before = [f(x) for x in CHECK]
    timer = timeit.Timer("f(1)", timer=time.perf_counter_ns, globals={"f": f})
    ns = timer.timeit(REPETITIONS)
    after = [f(x) for x in CHECK]
    if before != [x + 1 for x in CHECK] or after != before:
        raise ValueError("Unexpected ctypes values")
    return {"ns": ns, "count": REPETITIONS, "digest": fingerprint([before, after])}


def consume(tar, payload, compressed, chunks):
    """Time the public stream operation. Keep the independent content checks outside."""
    source = io.BytesIO(payload)
    mode = "r|gz" if compressed else "r|"
    files = []
    total = 0
    t0 = time.perf_counter_ns()
    with tar.open(fileobj=source, mode=mode) as stream:
        for member in stream:
            if not member.isfile():
                continue
            total += member.size
            if total > STREAM or not 0 <= member.size <= MEMBER:
                raise ValueError("Invalid size")
            with stream.extractfile(member) as f:
                if not chunks:
                    raw = f.read()
                else:
                    raw = b"".join(iter(lambda f=f: f.read(BLOCK), b""))
            if len(raw) != member.size:
                raise ValueError("Incomplete member")
            files.append((member.name, raw))
    ns = time.perf_counter_ns() - t0
    rows = [[name, len(buf), hashlib.sha256(buf).hexdigest()] for name, buf in files]
    return {"ns": ns, "count": len(rows), "digest": fingerprint(rows)}


def origin(module):
    actual = module.__file__
    if actual != "/module/tarfile.py":
        raise ValueError("Unexpected tar module resolution")
    with open(actual, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def trial(mode, order):
    output = {}
    if sorted(order) != [0, 1]:
        raise ValueError("Invalid stage order")
    if mode == "ctypes":
        import _ctypes
        import ctypes

        if not all(x.__file__.startswith("/build/") for x in (ctypes, _ctypes)):
            raise ValueError("Unexpected ctypes library")
        module = "ctypes"
        for index in order:
            output[index] = arithmetic(index == 1)
    elif mode in ("package", "whole", "chunks"):
        import tarfile

        module = origin(tarfile)
        buffers = {}
        for index, tag in enumerate(("gzip", "raw")):
            with open("/streams/" + tag, "rb") as f:
                buffers[index] = f.read(STREAM + 1)
            if len(buffers[index]) > STREAM:
                raise ValueError("Oversize input")
        for index in order:
            output[index] = consume(tarfile, buffers[index], index == 0, mode == "chunks")
    else:
        raise ValueError("Unknown workload")
    return {
        "module": module,
        "stages": [output[0], output[1]],
        "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


def tests(name):
    import runpy

    if name == "test_tarfile":
        import tarfile

        code = origin(tarfile)
    elif name == "test_ctypes":
        import _ctypes
        import ctypes

        if not all(x.__file__.startswith("/build/") for x in (ctypes, _ctypes)):
            raise ValueError("Wrong library")
        code = "ctypes"
    else:
        raise ValueError("Wrong test module")
    print("CHECKED_MODULE", code, flush=True)
    sys.argv = ["test", "-v", name]
    runpy.run_module("test", run_name="__main__")


if __name__ == "__main__":
    if sys.argv[1] == "tests":
        tests(sys.argv[2])
    else:
        print(json.dumps(trial(sys.argv[1], [int(i) for i in sys.argv[2]]), sort_keys=True))
