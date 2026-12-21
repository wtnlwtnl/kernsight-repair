# Checking the path-span shortcut

21 December 2026 UTC, after defining [the edit](ordered.patch) and
before measuring it. The original driver covered root contexts. The
expanded driver adds two opaque hygiene marks, one allocated after 65,536
fresh marks have been requested. In a smoke run, replacing **both** sides
of the comparison with the existing join allowed construction of 47,524
boundary pairs, 380,192 additional pairs involving a marked span and
400,000 generated root pairs. This setup check supplies no result on the
patch. The actual driver calls the candidate and the original function.

## One contract for the new early return

[guard.smt2](guard.smt2) is a hand transcription of the relevant
[64-bit layout](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_span/src/span_encoding.rs#L186-L233)
and [inline join](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_span/src/lib.rs#L1182-L1203).
The [manifest](manifest.json) pins both original modules, the caller,
the proposed diff, the model and the test driver. We permit any two
64-bit inputs for which an inline start plus length cannot overflow.
No assumption relates the order of the two operands. The original
slow return is one arbitrary value shared across the two expressions
for the same pair. This models forwarding exactly the same arguments.
It does not describe implementation details of the slow return.

Both Z3 and cvc5 report the [same results](guard.log.txt) for eight
queries. In order, they establish the following properties of the model.

| Query | Answer | Interpretation |
|---|---|---|
| Nontrivial early return | SAT | Distinct inputs can use the shortcut. |
| Underflow at subtraction | UNSAT | Reaching the subtraction implies a representable unsigned difference. |
| Shortcut bypasses a required slow call | UNSAT | Every early return also admits the existing fast path. |
| Different packed result | UNSAT | The proposed and original return values coincide under the assumptions. |
| Omit enclosure | SAT | A shorter second interval can truncate the hull. |
| Omit start order | SAT | The shortcut can use the wrong start even without underflow. |
| Omit both root checks | SAT | The constant zero can erase an equal nonzero context. |
| Omit length fit and truncate | SAT | Decoding the result can give the wrong length. |

For example, lengths of 6 and 1 at starts of 0 and 1 make the enclosure
check necessary. A first interval [2,3) followed by [0,4) needs the
start-order check. The last mutation compares the decoded length with
the true hull, so a freely chosen slow return cannot decide that example.
These mutations describe deliberate mistakes in the formula. They are
independent of the source builds in the experiment.

The check cannot detect a common transcription error, a change in
compiler side effects, a toolchain error or malformed spans. The driver
and diagnostic comparisons address some of these risks on finite inputs.

## Optional replay

Run the independent solvers from `rollups/` in a fresh Python environment
with the packages below. No solver is needed for the ordinary archive replay.

```sh
python -m pip install z3-solver==4.13.3.0 cvc5==1.3.1
python repair/check_guard.py | diff -u repair/guard.log.txt -
```

The script checks the hashes of the model and proposed edit and requires
each of the eight answers. Each solver can also read `guard.smt2` directly
with incremental SMT-LIB support.
