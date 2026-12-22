# Which part of a CI installation carries the contrast?

22 December 2026 UTC. Exploratory diagnostic after the
[tests-only panel](README.md). We have seen those instruction counts.
These four pairs have not yet been measured with the components
exchanged. Cross-version use might fail. We will preserve failures.

## Choice and motivation

Take every **full** build in the selected panel. This gives the three
cases passing 0.2% across local ranges (#163661, #166004, #166924) and
one case that passed it in the archive and lost it locally (#164355).
The selection is post hoc. All four compile without incremental state.
The first three `include-blob` configurations in event order have small
Rust sources but large generated inputs. Keep the same source and check
the generated blobs by digest across runs. Retain the costly optimized
`ctfe-stress-5` case.

## Intervention

For each pair use T, the tests-only version, and P, its exact parent.
Use the two existing CI installations, verifying both package digests
and the commit reported by each rustc. Distinguish the compiler side
(the executable, driver, bundled LLVM and tools) from the target
libraries under `lib/rustlib/x86_64-unknown-linux-gnu/lib`. Try the
four combinations PP, PT, TP and TT, **compiler first**. Exchange
unchanged files. Use the same path within a case. Do not edit metadata,
disable compiler checks or substitute other builds. If the compiler
cannot use one of these libraries, report it. Fall back to the two
original pairs and their component hashes for descriptive comparison.

Retain the version controls and captured command from the earlier
exercise. Verify a native invocation first. Check which compiler and
libraries were present. Compare all compatible combinations in seeded
order. Measure the final compiler process three times per combination
on a single logical CPU. The primary responses are instruction counts
on the original keys. Use medians and minimum against maximum, with
the same 0.2% threshold. Compare T and P compiler sides at each fixed
library, and T and P libraries at each fixed compiler. Report the
diagonal TT vs PP again. A consistent contrast at one fixed component
helps locate the observed difference. Such exchanges cannot identify
a specific optimization, attribute a difference to a test or measure
the frequency of a build effect.
