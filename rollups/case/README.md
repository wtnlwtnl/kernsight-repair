# Compiler diagnostic and rework

The [case plan](PLAN.md) fixed the probes before exercising these toolchains.
Seven official builds cover four within-parent contrasts. Each JSON Lines
file starts with the toolchain identity, followed by eight compiler
diagnostic checks and eighteen process records. Source code and binary
inputs are referenced by immutable version and digest in [assets.json](assets.json).

| Transition | Versions | Upstream evidence |
|---|---|---|
| Rollup | base → bundle | [#162487](https://github.com/rust-lang/rust/pull/162487#issuecomment-5592419591) |
| One probe | base → isolated | [#161423](https://github.com/rust-lang/rust/pull/161423#issuecomment-5597808296) |
| Revert | before_revert → revert | [#162523](https://github.com/rust-lang/rust/pull/162523) |
| Reimplementation | before_restore → restore | [#163936](https://github.com/rust-lang/rust/pull/163936) |

The alias test under experimental solver flags elicits the expected errors
at lines 29 and 37 in the rollup, probe and reimplementation. The old
base, the revert and the base of the reimplementation give only the error
at 37. The input fails to compile in all seven builds. An exit-code-only
check would miss the distinction. Also see
[the body-bound FIXME](https://github.com/rust-lang/rust/blob/0d885462f476c44cfe99dc52f7f32d10210c6d97/tests/ui/assumptions_on_binders/canonical-type-ops-body-bound.rs).
The final test expects a rejection even though its comment says the
borrow should be accepted. The word *conforms* in [case_ui.csv](../results/case_ui.csv)
means agreement with the recorded expectations only.

[Per-input effects](../results/case_cpu.csv) use Cachegrind Ir from three
fresh launches per build and crate. In each row a basis point (bp) is
0.01%. The central estimate is the change between the two medians. The
extremes are all-pairs extrema across the repeats, not confidence limits.
No elapsed time, joint effect of the six members, or deployment safety
can be read off these numbers. See the [observations](observations/) and
[three-launch ranges](../results/case_runs.csv).

From the rollups directory, run `python src/local.py --part case` for an
offline recount. The optional full rerun downloads about a gigabyte
of binaries and needs a compatible Linux environment.
