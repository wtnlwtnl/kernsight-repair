"""A test can witness a loss only if the installed version passes it."""

from collections import Counter

ROLES = ("base", "head")


def summary(studies, retained, seed):
    if list(studies) != list(retained):
        raise ValueError("Mismatched retained records")
    result = {}
    for side in ROLES:
        by_case = {}
        total = Counter()
        for key, trial in studies.items():
            narrow = retained[key]["choice"] == "narrow"
            if set(trial) != set(ROLES):
                raise ValueError("Missing an endpoint")
            table = trial[side]
            eligible = table["tests"]
            if len(set(eligible) | set(table["excluded"])) != len(eligible) + len(
                table["excluded"]
            ):
                raise ValueError("Repeated tests")
            row = Counter(
                {
                    "tests": len(eligible),
                    "excluded": len(table["excluded"]),
                    "witnesses": 0,
                    "full_loss": 0,
                    "policy_loss": 0,
                    "policy_only": 0,
                    "full_only": 0,
                    "base_pass": 0,
                    "head_pass": 0,
                    "policy_pass": 0,
                    "endpoint_pass": 0,
                }
            )
            for index, (test, outcome) in enumerate(sorted(eligible.items())):
                expected = (*ROLES, "narrow") if narrow else ROLES
                if (
                    set(outcome) != {"seed", *expected}
                    or outcome["seed"] != seed + index
                    or not test.startswith("sympy/")
                    or "::test_" not in test
                    or any(not isinstance(outcome[k], str) or not outcome[k] for k in expected)
                ):
                    raise ValueError("Mismatched trial")
                base = outcome["base"] == "pass"
                head = outcome["head"] == "pass"
                kept = outcome["narrow" if narrow else "head"] == "pass"
                row["base_pass"] += base
                row["head_pass"] += head
                row["policy_pass"] += kept
                row["endpoint_pass"] += outcome[side] == "pass"
                row["witnesses"] += base
                row["full_loss"] += base and not head
                row["policy_loss"] += base and not kept
                row["full_only"] += base and head and not kept
                row["policy_only"] += base and kept and not head
            by_case[key] = dict(row)
            total.update(row)
        result[side] = {"cases": by_case, "all": dict(total)}
    return result
