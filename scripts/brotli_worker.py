"""The optional, local native binding. Only load libraries built in an owned folder."""

from __future__ import annotations

import ctypes as ct
import random
import time
from dataclasses import dataclass

import brotli_data as source

EXCERPT = 32768


@dataclass(frozen=True)
class Binding:
    version: str
    quality: int
    window: int

    def __post_init__(self):
        if (
            self.version not in source.RELEASES
            or type(self.quality) is not int
            or type(self.window) is not int
            or not 0 <= self.quality <= 11
            or not 10 <= self.window <= 24
        ):
            raise ValueError("Unknown encoder configuration")


def binding(spec, mask):
    if type(mask) is not int or not 0 <= mask <= 7:
        raise ValueError("Unknown action")
    old, now = spec["old"], spec["new"]
    return Binding(
        (old if mask & 4 else now)[0], (old if mask & 1 else now)[1], (old if mask & 2 else now)[2]
    )


def request(corpus, token):
    rand = random.Random(token)
    data = corpus[rand.choice(source.TRAIN)]
    pos = rand.randrange(len(data) - EXCERPT + 1)
    return data[pos : pos + EXCERPT]


class Native:
    def __init__(self, folder):
        self.plan = source.validate(folder)
        self.files = {
            n: (folder / "corpus" / n).read_bytes() for n in (*source.TRAIN, *source.EDGES)
        }
        self.libraries = {}
        self.encoders = {}
        self.decoder = None
        self.active = None
        self.bindings = None
        self.boundaries = {}
        for version in source.RELEASES:
            lib = ct.CDLL(
                str((folder / (version + ".so")).resolve(strict=True)), mode=ct.RTLD_LOCAL
            )
            self.libraries[version] = lib
            tail = [ct.c_size_t, ct.c_char_p, ct.POINTER(ct.c_size_t), ct.c_void_p]
            if version in source.RELEASES[:2]:
                lib.KsEncode.argtypes = [ct.c_int] * 2 + tail
                lib.KsEncode.restype = ct.c_int
                self.encoders[version] = (lib.KsEncode, ())
            else:
                lib.BrotliEncoderCompress.argtypes = [ct.c_int] * 3 + tail
                lib.BrotliEncoderCompress.restype = ct.c_int
                self.encoders[version] = (lib.BrotliEncoderCompress, (0,))
            if version == source.RELEASES[-1]:
                lib.BrotliDecoderDecompress.argtypes = tail
                lib.BrotliDecoderDecompress.restype = ct.c_int
                self.decoder = lib.BrotliDecoderDecompress

    def configure(self, spec, panel):
        if len(panel) != len(source.EDGES) or len(set(panel)) != len(panel):
            raise ValueError("Need one fresh token per behavior check")
        self.boundaries = dict(zip(panel, source.EDGES, strict=True))
        self.bindings = tuple(binding(spec, m) for m in range(8))
        self.activate(0)

    def activate(self, mask):
        if self.bindings is None or type(mask) is not int or mask not in range(8):
            raise ValueError("Choose an installed configuration first")
        self.active = mask

    def run(self, setting, raw):
        if not isinstance(raw, bytes) or len(raw) > 1 << 20:
            raise ValueError("Only bounded local sample data is supported")
        f, mode = self.encoders[setting.version]
        out = ct.create_string_buffer(len(raw) * 3 + 65536)
        used = ct.c_size_t(len(out))
        args = (setting.quality, setting.window, *mode, len(raw), raw, ct.byref(used), out)
        start = time.perf_counter_ns()
        result = f(*args)
        elapsed = time.perf_counter_ns() - start
        if result != 1 or not 0 < used.value <= len(out):
            raise RuntimeError(f"No valid compressed buffer for {setting}")
        size = ct.c_size_t(max(1, len(raw)))
        restored = ct.create_string_buffer(size.value)
        ok = self.decoder(used.value, ct.cast(out, ct.c_char_p), ct.byref(size), restored)
        valid = ok == 1 and size.value == len(raw) and restored.raw[: size.value] == raw
        return (max(1, elapsed), used.value), valid

    def measure(self, seed, edge):
        if bool(seed in self.boundaries) != edge:
            raise ValueError("Wrong behavior request")
        raw = self.files[self.boundaries[seed]] if edge else request(self.files, seed)
        counters, valid = self.run(self.bindings[self.active], raw)
        if self.active == 0 and not valid:
            raise RuntimeError("The unchanged encoder failed the decoder check")
        return counters, "ok" if valid else f"invalid:{self.active}"


def preflight(folder):
    codec = Native(folder)
    # Fixed development inputs only, separate from the experiment.
    samples = (b"", b"File browser " * 341, bytes(range(256)) * 89)
    passed = 0
    losses = []
    for tag in source.RELEASES:
        for q in (0, 1, 4, 9, 10, 11):
            for w in (10, 16, 24):
                for j, b in enumerate(samples):
                    _, valid = codec.run(Binding(tag, q, w), b)
                    if not valid:
                        losses.append((tag, q, w, j))
                    passed += int(valid)
        print(tag, "cumulative", passed, len(losses), flush=True)
    if losses:
        raise ValueError(losses[:20])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-build", type=source.Path, required=True)
    preflight(parser.parse_args().local_build)
