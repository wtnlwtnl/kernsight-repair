import numpy as np
import pandas as pd
from scipy.stats import multivariate_t

from kernsight import bayes, rcaeval


def test_unpruned_matches_direct_student_predictive():
    rng = np.random.default_rng(32)
    x = rng.normal(size=(13, 3))
    x[7:] += 2.0
    path = bayes.bayesian(x, states=len(x) + 1, recent=3)
    prob = [1.0]
    for t, sample in enumerate(x):
        likelihood = []
        for age, p in enumerate(prob):
            rows = x[t - age : t]
            center = rows.sum(0) / (age + 1)
            scatter = np.eye(3) + rows.T @ rows - (age + 1) * np.outer(center, center)
            likelihood.append(p * multivariate_t.pdf(sample, center, scatter / (age + 1), age + 2))
        current = np.array(likelihood)
        prob = np.r_[0.02, 0.98 * current / current.sum()]
        assert prob.argmax() == path.mode[t]
        if t >= 3:
            odds = current[:3].sum() / current[3:].sum()
            np.testing.assert_allclose(path.log_odds[t], np.log(odds), atol=1e-10)
    assert path.discarded.max() == 0


def test_bayes_and_scan_prefix():
    r = np.random.default_rng(528)
    frame = pd.DataFrame(
        {"time": np.arange(415), "svc_latency": r.random(415), "svc_cpu": r.random(415)}
    )
    test, _scan, post = bayes.process(rcaeval.transform(frame), frame.columns, states=8)
    frame.loc[295:, "svc_latency"] = 10000.0
    more, _, future = bayes.process(rcaeval.transform(frame), frame.columns, states=8)
    for key in test:
        np.testing.assert_array_equal(test[key][:59], more[key][:59])
    np.testing.assert_array_equal(post.mode[:59], future.mode[:59])
