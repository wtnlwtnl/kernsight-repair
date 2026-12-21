# Does the difference require the external linker?

21 December 2026 UTC. This is a follow-up diagnostic. We know the Linux
and Windows results on the [nine official compilers](README.md). We also
know the two hello workloads on the 24 edited source trees in
[#165760](../factorial/LINK.md). Keeping A increases instructions versus
removing it by more than 2.7% when building an executable, but by less
than 0.08% in absolute value on object output. Cachegrind already omits a
separate profile of the child linker. We want to locate the work more
precisely. No measurement with the intermediate mode has been made.

## Observable implication

In this version, asking rustc to produce the material for a future link
can require it to work out exported names and calling conventions.
[The initial patch](https://github.com/rust-lang/rust/pull/165458/files)
consults the calling convention even for non-Windows symbols.
[The compiler](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_interface/src/queries.rs#L119-L148)
can serialize the link inputs to an `.rlink` file and return before
calling the linking backend. This permits three observations on exactly
the same binary and program.

1. Emit just an object with `--emit=obj`.
2. Request linking but stop at the serialized inputs with
   `--emit=link -Zno-link`.
3. Request normal linking with `--emit=link`.

In the 2021-edition ABI suite, retain both the small executable and the
64-export shared library. Keep their options fixed, including the single
front-end thread and single codegen unit, the inputs and all nine versions.
Require a nonempty output of the requested type. Do not run the products.
Inspect the provider count for `fn_abi_of_instance_raw` on separate
self-profile runs, as before. Use three fresh Cachegrind processes per
combination in seeded shuffled order. Fix the reference pairs to those
from the ABI study. Report the median ratios, separated ranges and query
differences in **all** three modes. Show differences between the two
log contrasts for the stop and object modes. Do not compare absolute
costs across different output products as a measure of speedup.

We expect the extra queries on the initial isolated change and the
opposite shift on the revert to be present already with serialized link
inputs and reduced or absent when emitting an object. We expect the
replacement trial to avoid the increase. If the instruction contrast
appears only with normal linking, the earlier internal work alone
cannot explain the result. If the provider count does not change at
this boundary, it cannot distinguish these modes. Agreement can locate
a step but cannot give the cost of an individual query. The two
programs are selected mechanism probes with known outcomes for full
linking.
