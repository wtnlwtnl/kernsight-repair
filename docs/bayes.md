# Additional change detector comparisons

The first RCAEval run contained the **ranking component** of BARO on fixed
windows, not a Bayesian detector. This extension addresses that limitation on
the same RCAEval partition. It follows inspection of previous results.
It is an adaptation for streaming comparison, not a reproduction of the
published numbers. Reference [BARO](https://doi.org/10.1145/3660805) and
[the authors' code](https://github.com/phamquiluan/baro/blob/main/baro/anomaly_detection.py).

Use completed five-second blocks. Keep the available latency and error
channels except queue-master and rabbitmq. The published implementation uses
whole-record min-max scaling. To prevent future values in this online
comparison, derive min and range from just the 36 initial blocks and use a
minimum range of 0.001 seconds for latency and one unit for errors. Constant
startup channels are retained. Use the multivariate Student-t predictive
density with prior mean zero, prior strength 1, unit scale, degrees of
freedom d+1 and a hazard of 1/50. Track up to 32 states including reset.
Report numerical approximation diagnostics. Compare an untuned drop in
the MAP run length (absolute step >1) with a calibrated detector using the
log odds of a recent run of 1 to 6 blocks vs longer runs, conditional on
growth. Use the same sustained threshold rule and held-out source normal
prefixes as RCAEval for the latter. At the first alarm, rank using the
maximum positive robust score in the last six complete blocks against the
previous 36 available blocks. Score with no alarm retries. Also compare a
two-sided standardized mean scan on the same scaled service-level features
as our transfer study. Do not retune against these test cases.
