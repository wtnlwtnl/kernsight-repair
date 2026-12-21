# Temporal diagnostic

Decided after the first provisional score reported in [EXTENSIONS.md](EXTENSIONS.md).
An interface probe on 6–11 September showed both transitions in the master
timeline and the format of one compiler series. No breakpoint scores have
been computed. This is exploratory and separate from the original endpoint.

* Obtain raw x86 instruction series on the default LLVM backend, for
  frontend thread counts 1 and 4, July 2026 through 20 December UTC.
  Use master build order and match by full commit. Compare both endpoints
  to the service comparisons at single precision. Reject interpolated
  points and gaps. Explicitly report the supported denominator.
* Take five measured positions immediately before a rollup and five
  starting with the rollup, with its actual base immediately preceding it.
  Fit a single two-level step on the original counter using absolute loss
  and, separately, squared loss. Require at least three observations on
  either side. Ask whether the unique best split is the recorded transition
  and goes up. Also count upward shifts in the two five-observation medians.
  No split is supplied to the fitting step. A split is fitted even on a flat
  or noisy sequence, so a tie or a downward step is not corroboration.
* Apply this to bundle flags and to non-flagged cells of the same benchmark
  names in the complete sample. Check what remains of the member gains on
  supported and corroborated cells. Repeat at window widths 4 and 7 with
  at least two or three observations per side, respectively.
* These fits require future data. Centering on a reported transition can
  exaggerate agreement. Nearby commits and reversions affect the step.
  Keep the fits out of any online replay. This is a persistence check,
  without a known changepoint oracle or a detection accuracy claim.
