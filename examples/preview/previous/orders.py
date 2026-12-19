def positions(wanted, products):
    index = {p: i for i, p in enumerate(products)}
    return [index[p] for p in wanted]


def describe(n):
    return f"Items: {n}"
