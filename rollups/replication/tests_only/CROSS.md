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
## Outcome

The [16 installation checks](../results/exchange_tasks.csv) include
**eight failures**. In both directions all four pairs produced Rust's
library version error `E0514`. Four also reported `E0425`. No mixed
combination contributed an instruction count. The four comparisons
holding the compiler or libraries constant are therefore **unavailable**
on all four problems. The zeroes in the last two columns of the
[summary](../results/exchange_summary.csv) for those comparisons have
a denominator of zero.

The original combinations all ran. Their 24 new executions give the
following contrasts, conditional on build and input. The last column
compares the smallest T count to the largest P count.

| Rollup | T | Input cell | Median T over P | Across ranges |
|---|---|---:|---:|---:|
| #163661 | #163651 | 243 | +0.4378% | +0.4377% |
| #164355 | #164335 | 247 | +0.0004% | −0.0054% |
| #166004 | #165919 | 243 | +0.4621% | +0.4607% |
| #166924 | #166735 | 95 | +0.3378% | +0.3378% |

At a margin of 0.2%, each retained its previous classification.
See the [direct contrasts](../results/exchange_contrasts.csv). In
all four pairs **all three** of `rustc`, the driver and LLVM differed
in [`.text` size and digest](../results/exchange_sections.csv).
The differences extend into executable sections. They do not explain
which executed instructions differed. The component experiment could
not separate the effects of the compiler and the target libraries.

## Reproduction

Run `python -S src/exchange_results.py` in the study directory for
offline checks. For a fresh run, use the same prepared lab, CPU,
environment, paths and prerequisites as in the
[tests-only exercise](README.md). The host needs GNU `readelf`.

```sh
taskset -c "$cpu" python replication/exchange.py "$temp/lab" "$temp/cross" --sections "$temp/sections"
python -S src/exchange_results.py --observed "$temp/cross" --sections "$temp/sections" --output "$temp/cross-results"
```

The archived installation checks include the incompatible outcomes.
The script does not exchange source code, alter version checks or
supply estimates for invocations that failed.
