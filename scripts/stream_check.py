"""Fixed public and internal read examples. Run separately from all clocks."""

import bz2
import gzip
import hashlib
import io
import json
import lzma
import sys
import tarfile

SIZES = (0, 1, 512, 10239, 10240, 10241, 81927)
FORMATS = ("tar", "gz", "bz2", "xz")
QUESTIONS = ("public", "explicit", "whole", "tail", "eof")


def fixture(n):
    contents = bytes((19 * i + 73) % 256 for i in range(n))
    dst = io.BytesIO()
    with tarfile.open(fileobj=dst, mode="w:", format=tarfile.USTAR_FORMAT) as writer:
        entry = tarfile.TarInfo("file")
        entry.size = n
        writer.addfile(entry, io.BytesIO(contents))
    raw = bytearray(dst.getvalue())
    # The 2018 writer uses octal zeroes in both device fields on regular files.
    # Reproduce those bytes in the later, independent checker too.
    raw[329:345] = b"0000000\x00" * 2
    raw[148:156] = b" " * 8
    raw[148:156] = b"%06o\x00 " % sum(raw[:512])
    return contents, bytes(raw)


def compress(raw, tag):
    if tag == "tar":
        return raw
    if tag == "gz":
        buffer = io.BytesIO()
        with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as f:
            f.write(raw)
        return buffer.getvalue()
    return {"bz2": bz2.compress, "xz": lzma.compress}[tag](raw)


def check(x, target, pos, final):
    if type(x) is not bytes:
        return "type/" + type(x).__name__
    if x != target:
        return "different"
    if pos != final:
        return "position"
    return "ok"


def one(question, payload, tag, contents, raw, counts):
    source = io.BytesIO(payload)
    if question == "public":
        code = tarfile._Stream.read.__code__

        def inspect(frame, event, arg):
            if event == "call" and frame.f_code is code:
                counts[int(frame.f_locals["size"] is None)] += 1

        prior = sys.getprofile()
        sys.setprofile(inspect)
        try:
            with tarfile.open(fileobj=source, mode="r|" + ("" if tag == "tar" else tag)) as bundle:
                entry = bundle.next()
                if not entry or entry.name != "file":
                    return "missing"
                with bundle.extractfile(entry) as member:
                    return check(member.read(), contents, member.tell(), len(contents))
        finally:
            sys.setprofile(prior)
    obj = tarfile._Stream("memory", "r", tag, source, 10240)
    try:
        if question == "explicit":
            return check(obj.read(len(raw) + 1), raw, obj.tell(), len(raw))
        start = {"tail": 17, "whole": 0, "eof": len(raw)}[question]
        if start:
            first = check(obj.read(start), raw[:start], obj.tell(), start)
            if first != "ok":
                return "prefix/" + first
        return check(obj.read(), raw[start:], obj.tell(), len(raw))
    finally:
        obj.close()


def run():
    report = []
    for n in SIZES:
        contents, plain = fixture(n)
        for tag in FORMATS:
            payload = compress(plain, tag)
            counts = [0, 0]
            result = {}
            for q in QUESTIONS:
                try:
                    result[q] = one(q, payload, tag, contents, plain, counts)
                except (
                    TypeError,
                    ValueError,
                    OSError,
                    EOFError,
                    tarfile.TarError,
                    lzma.LZMAError,
                ) as exc:
                    result[q] = "error/" + type(exc).__name__
            report.append(
                {
                    "size": n,
                    "format": tag,
                    "calls": counts,
                    "results": result,
                    "tar": hashlib.sha256(plain).hexdigest(),
                }
            )
    return report


if __name__ == "__main__":
    if tarfile.__file__ != "/module/tarfile.py":
        raise ValueError("Unexpected module")
    with open(tarfile.__file__, "rb") as f:
        print(json.dumps({"source": hashlib.sha256(f.read()).hexdigest(), "cases": run()}))
