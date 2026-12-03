from statistics import median


def summarize(pairs, threshold, universe="all"):
    values = [
        (a, b)
        for a, b in pairs
        if universe == "all" or (a is not None and a >= threshold)
    ]
    n = len(values)
    a = sum(b is not None and b >= threshold for _, b in values)
    k = sum(b is not None for _, b in values)
    u = n - k
    changes = [
        100 * (b / r - 1)
        for r, b in values
        if r is not None and r > 0 and b is not None
    ]
    result = dict(
        N=n,
        A=a,
        B=k - a,
        U=u,
        lower=a / n if n else None,
        upper=(a + u) / n if n else None,
        coverage=k / n if n else None,
        known_only=a / k if k else None,
        pair_count=len(changes),
        median_change=median(changes) if changes else None,
    )
    assert a + result["B"] + u == n
    return result
