# Transport test on new runs for the positive events

21 December 2026 UTC. This is a post-selection stress test. The archive is
already scored. We have inspected lists of eligible tasks, their original
instruction counts and the discussion of #165151. All 31 positive events
enter this inventory, including the pilot. No outcome of a local repeat
will be used to substitute an easier or more favorable event.

1. Pick a best member A by largest number of matches, breaking ties by the
   successful roster order. Among the extra cells matched only outside A,
   pick the one with the smallest base instruction count, then the smallest
   numeric cell ID. This deliberately favors inexpensive compiles. Pick the
   first other member B in roster order that matches it. Take the exact CI
   versions for the parent P, whole rollup W and the two probes A and B.
   Verify the commit of every rustc. Record hashes and any failures.
2. Attempt workloads with a service baseline up to three billion user
   instructions first. Attempt more expensive cases separately as resources
   allow. Show every missing event and the reason. Use a common snapshot of
   the Rust compiler performance suite as in the factorial test, or a prior
   snapshot if an input is missing. Keep the benchmark, profile and scenario,
   as far as local support permits. Record deviations. Replay a patched
   or unchanged incremental compilation from a fresh incremental setup in
   each replicate. Use identical flags, sources and paths within each task.
   Record all commands needed to prepare the final measured process.
3. Run the final compiler or rustdoc under Cachegrind in three fresh
   processes per variant and task. Measure user instruction references,
   not wall time. Shuffle variant order within event with a fixed seed.
   The measurement tool, environment and wrapper differ from rustc-perf.
   No claim that the original noise thresholds apply locally.
4. For each selected task report three nested checks using the medians:
   B costs more than A, which cancels the common P; B also costs more
   than P; in addition W costs more than P. Report min/max separation of
   repeated runs as a stricter diagnostic. Also evaluate 0.1%, 0.2% and
   0.5% local margins for the B versus A, B versus P and W versus P
   contrasts. For comparison, report what held in the original data.
   Show results on the full list and after dropping the motivating examples
   #165151, #165760 and the pilot list. Preserve failures and ties.
5. These cases were selected for an excess in the original data. Count the
   rollup once. The test addresses reproducibility of one low-cost contrast
   per positive rollup. It does not re-estimate prevalence, test every match,
   or supply an independent sample of software changes.
