#!/usr/bin/env python3
"""Small statistics library (stdlib only): summaries, quantiles, correlation, OLS,
one-way ANOVA, chi-square independence, skewness/kurtosis, IQR/z outliers, p-values.

All formulas are textbook; p-values use regularised incomplete beta/gamma
(continued-fraction / series) so no SciPy is required.
"""
from __future__ import annotations

import math


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def variance(xs, ddof=1):
    xs = [x for x in xs if x is not None]
    n = len(xs)
    if n - ddof <= 0:
        return None
    m = sum(xs) / n
    return sum((x - m) ** 2 for x in xs) / (n - ddof)


def sd(xs, ddof=1):
    v = variance(xs, ddof)
    return math.sqrt(v) if v is not None else None


def quantile(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return xs[lo]
    return xs[lo] * (hi - pos) + xs[hi] * (pos - lo)


def median(xs):
    return quantile(xs, 0.5)


def skewness(xs):
    xs = [x for x in xs if x is not None]
    n = len(xs)
    if n < 3:
        return None
    m = sum(xs) / n
    s = math.sqrt(sum((x - m) ** 2 for x in xs) / n)
    if s == 0:
        return 0.0
    return sum(((x - m) / s) ** 3 for x in xs) / n


def kurtosis(xs):
    xs = [x for x in xs if x is not None]
    n = len(xs)
    if n < 4:
        return None
    m = sum(xs) / n
    s = math.sqrt(sum((x - m) ** 2 for x in xs) / n)
    if s == 0:
        return 0.0
    return sum(((x - m) / s) ** 4 for x in xs) / n - 3.0


def pearson(xs, ys):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    n = len(pairs)
    if n < 3:
        return None
    mx = sum(p[0] for p in pairs) / n
    my = sum(p[1] for p in pairs) / n
    sxx = sum((p[0] - mx) ** 2 for p in pairs)
    syy = sum((p[1] - my) ** 2 for p in pairs)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pairs)
    if sxx == 0 or syy == 0:
        return None
    return sxy / math.sqrt(sxx * syy)


def solve_linear(a, b):
    """Gaussian elimination with partial pivoting; returns solution or None."""
    n = len(a)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return None
        m[col], m[piv] = m[piv], m[col]
        pv = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= pv
        for r in range(n):
            if r != col and abs(m[r][col]) > 0:
                f = m[r][col]
                for j in range(col, n + 1):
                    m[r][j] -= f * m[col][j]
    return [m[i][n] for i in range(n)]


def ols(y, X):
    """OLS with intercept. y: list; X: list of feature lists (same n). Returns dict or None."""
    rows = [(yi, [1.0] + list(xi)) for yi, xi in zip(y, X) if yi is not None and all(v is not None for v in xi)]
    n = len(rows)
    p = len(X[0]) + 1 if X else 1
    if n <= p:
        return None
    yv = [r[0] for r in rows]
    Xm = [r[1] for r in rows]
    xtx = [[sum(Xm[k][i] * Xm[k][j] for k in range(n)) for j in range(p)] for i in range(p)]
    xty = [sum(Xm[k][i] * yv[k] for k in range(n)) for i in range(p)]
    beta = solve_linear(xtx, xty)
    if beta is None:
        return None
    yhat = [sum(beta[j] * Xm[k][j] for j in range(p)) for k in range(n)]
    ybar = sum(yv) / n
    sst = sum((y - ybar) ** 2 for y in yv)
    sse = sum((yv[k] - yhat[k]) ** 2 for k in range(n))
    r2 = 1 - sse / sst if sst > 0 else None
    adj = (1 - (1 - r2) * (n - 1) / (n - p)) if r2 is not None and n > p else None
    sigma2 = sse / (n - p) if n > p else None
    try:
        xtx_inv = [[0.0] * p for _ in range(p)]
        for j in range(p):
            e = [1.0 if i == j else 0.0 for i in range(p)]
            col = solve_linear([row[:] for row in xtx], e)
            if col is None:
                xtx_inv = None
                break
            for i in range(p):
                xtx_inv[i][j] = col[i]
        se = [math.sqrt(max(0.0, sigma2 * xtx_inv[j][j])) if (xtx_inv and sigma2 is not None) else None for j in range(p)]
    except Exception:  # noqa: BLE001
        se = [None] * p
    return {"n": n, "p": p, "beta": beta, "se": se, "r2": r2, "adj_r2": adj, "sse": sse, "sst": sst}


# ---------------------------------------------------------------- distributions
def _gamma_series(a, x):
    """Lower regularised incomplete gamma P(a,x) via series."""
    if x <= 0:
        return 0.0
    ap = a
    s = 1.0 / a
    term = s
    for _ in range(500):
        ap += 1
        term *= x / ap
        s += term
        if abs(term) < abs(s) * 1e-15:
            break
    return s * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a, x):
    """Upper regularised incomplete gamma Q(a,x) via continued fraction."""
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gammaincc(a, x):
    if x <= 0:
        return 1.0
    if x < a + 1:
        return 1 - _gamma_series(a, x)
    return _gamma_cf(a, x)


def chi2_sf(x, df):
    if x <= 0:
        return 1.0
    return gammaincc(df / 2.0, x / 2.0)


def f_sf(f, d1, d2):
    if f <= 0:
        return 1.0
    x = d2 / (d2 + d1 * f)
    return betainc(d2 / 2.0, d1 / 2.0, x)


def _betacf(a, b, x):
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c = 1
    d = 1 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1 / d
    h = d
    for m in range(1, 500):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return h


def betainc(a, b, x):
    """Regularised incomplete beta I_x(a,b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1 - bt * _betacf(b, a, 1 - x) / b


def anova(groups):
    """One-way ANOVA from {label: [values]} -> {F,p,df1,df2,...}."""
    groups = {k: [v for v in vs if v is not None] for k, vs in groups.items()}
    groups = {k: vs for k, vs in groups.items() if vs}
    k = len(groups)
    n = sum(len(vs) for vs in groups.values())
    if k < 2 or n <= k:
        return None
    grand = sum(sum(vs) for vs in groups.values()) / n
    ssb = sum(len(vs) * (sum(vs) / len(vs) - grand) ** 2 for vs in groups.values())
    ssw = sum(sum((x - sum(vs) / len(vs)) ** 2 for x in vs) for vs in groups.values())
    df1, df2 = k - 1, n - k
    if df2 <= 0 or ssw == 0:
        return None
    F = (ssb / df1) / (ssw / df2)
    return {"F": F, "p": f_sf(F, df1, df2), "df1": df1, "df2": df2, "n": n, "k": k}


def chi_square(table):
    """table: list of rows of counts; returns chi2, p, dof."""
    rows = [r for r in table if sum(r) > 0]
    k = len(rows)
    c = len(rows[0]) if k else 0
    if k < 2 or c < 2:
        return None
    total = sum(sum(r) for r in rows)
    col = [sum(r[j] for r in rows) for j in range(c)]
    chi2 = 0.0
    for i in range(k):
        ri = sum(rows[i])
        for j in range(c):
            exp = ri * col[j] / total
            if exp > 0:
                chi2 += (rows[i][j] - exp) ** 2 / exp
    dof = (k - 1) * (c - 1)
    return {"chi2": chi2, "p": chi2_sf(chi2, dof), "dof": dof, "n": total}


def outlier_stats(xs, iqr_k=1.5):
    xs = [x for x in xs if x is not None]
    if len(xs) < 4:
        return {"q1": None, "q3": None, "iqr": None, "low": None, "high": None, "n_iqr": 0, "n_z3": 0}
    q1, q3 = quantile(xs, 0.25), quantile(xs, 0.75)
    iqr = q3 - q1
    low, high = q1 - iqr_k * iqr, q3 + iqr_k * iqr
    n_iqr = sum(1 for x in xs if x < low or x > high)
    m = sum(xs) / len(xs)
    s = sd(xs)
    n_z3 = sum(1 for x in xs if s and abs((x - m) / s) > 3) if s else 0
    return {"q1": q1, "q3": q3, "iqr": iqr, "low": low, "high": high, "n_iqr": n_iqr, "n_z3": n_z3}


def summary(xs):
    xs = [x for x in xs if x is not None]
    return {
        "n": len(xs),
        "mean": mean(xs),
        "sd": sd(xs),
        "median": median(xs),
        "q1": quantile(xs, 0.25),
        "q3": quantile(xs, 0.75),
        "min": min(xs) if xs else None,
        "max": max(xs) if xs else None,
        "skew": skewness(xs),
        "kurtosis": kurtosis(xs),
    }
