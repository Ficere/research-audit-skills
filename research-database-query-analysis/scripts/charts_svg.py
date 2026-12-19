#!/usr/bin/env python3
"""Minimal dependency-free SVG charts (text output) for the analysis report."""
from __future__ import annotations

import html
import math


def esc(s):
    return html.escape(str(s), quote=True)


PALETTE = ["#2f6fb3", "#d9822b", "#3a9d5d", "#b44a4a", "#7d5ba6", "#4f8f8f", "#8a7a4a", "#c25b8a"]


def _frame(w, h, title, xlabel="", ylabel="", margins=(55, 20, 40, 55)):
    ml, mr, mt, mb = margins
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        f'<text x="{w/2:.0f}" y="18" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" font-size="14" font-weight="bold">{esc(title)}</text>',
    ]
    return parts, ml, mr, mt, mb


def _axes(parts, w, h, ml, mr, mt, mb, xlabel, ylabel, xmax=1.0, ymax=1.0, xmin=0.0, ymin=0.0):
    x0, y0 = ml, h - mb
    x1, y1 = w - mr, mt
    parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" stroke="#333"/>')
    parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}" stroke="#333"/>')
    for i in range(5):
        frac = i / 4
        yv = ymin + (ymax - ymin) * frac
        y = y0 - (y0 - y1) * frac
        parts.append(f'<line x1="{x0-4}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="#e5e5e5"/>')
        parts.append(f'<text x="{x0-6}" y="{y+4:.1f}" text-anchor="end" font-family="Helvetica,Arial" font-size="9" fill="#555">{yv:.3g}</text>')
    for i in range(5):
        frac = i / 4
        xv = xmin + (xmax - xmin) * frac
        x = x0 + (x1 - x0) * frac
        parts.append(f'<line x1="{x:.1f}" y1="{y0}" x2="{x:.1f}" y2="{y0+4}" stroke="#333"/>')
        parts.append(f'<text x="{x:.1f}" y="{y0+16}" text-anchor="middle" font-family="Helvetica,Arial" font-size="9" fill="#555">{xv:.3g}</text>')
    if xlabel:
        parts.append(f'<text x="{(x0+x1)/2:.0f}" y="{h-6}" text-anchor="middle" font-family="Helvetica,Arial" font-size="10">{esc(xlabel)}</text>')
    if ylabel:
        parts.append(f'<text transform="translate(14,{(y0+y1)/2:.0f}) rotate(-90)" text-anchor="middle" font-family="Helvetica,Arial" font-size="10">{esc(ylabel)}</text>')
    return x0, y0, x1, y1


def _num_bounds(vals, pad=0.05):
    vals = [v for v in vals if v is not None]
    if not vals:
        return 0.0, 1.0
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return lo - 1, hi + 1
    d = (hi - lo) * pad
    return lo - d, hi + d


def histogram(values, title, xlabel, bins=20, w=640, h=380):
    vals = [v for v in values if v is not None]
    parts, ml, mr, mt, mb = _frame(w, h, title, xlabel)
    if not vals:
        parts.append('<text x="320" y="190" text-anchor="middle">no numeric values</text></svg>')
        return "\n".join(parts)
    lo, hi = _num_bounds(vals)
    counts = [0] * bins
    for v in vals:
        idx = min(bins - 1, max(0, int((v - lo) / (hi - lo) * bins)))
        counts[idx] += 1
    ymax = max(counts) * 1.1 or 1
    x0, y0, x1, y1 = _axes(parts, w, h, ml, mr, mt, mb, xlabel, "count", xmax=hi, ymax=ymax, xmin=lo)
    bw = (x1 - x0) / bins
    for i, c in enumerate(counts):
        bh = (y0 - y1) * c / ymax
        x = x0 + i * bw
        parts.append(f'<rect x="{x:.1f}" y="{y0-bh:.1f}" width="{max(1,bw-1):.1f}" height="{bh:.1f}" fill="#2f6fb3" fill-opacity="0.75"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def bar(labels, counts, title, xlabel="", ylabel="count", w=640, h=380):
    parts, ml, mr, mt, mb = _frame(w, h, title, xlabel, ylabel)
    if not labels:
        parts.append('<text x="320" y="190" text-anchor="middle">no categories</text></svg>')
        return "\n".join(parts)
    ymax = max(counts) * 1.15 or 1
    x0, y0, x1, y1 = _axes(parts, w, h, ml, mr, mt, mb, xlabel, ylabel, xmax=len(labels), ymax=ymax, xmin=0)
    bw = (x1 - x0) / len(labels)
    for i, (lab, c) in enumerate(zip(labels, counts)):
        bh = (y0 - y1) * c / ymax
        x = x0 + i * bw + bw * 0.15
        parts.append(f'<rect x="{x:.1f}" y="{y0-bh:.1f}" width="{bw*0.7:.1f}" height="{bh:.1f}" fill="{PALETTE[i % len(PALETTE)]}" fill-opacity="0.8"/>')
        parts.append(f'<text x="{x+bw*0.35:.1f}" y="{y0-bh-3:.1f}" text-anchor="middle" font-size="9">{c}</text>')
        short = str(lab)
        if len(short) > 16:
            short = short[:15] + "…"
        parts.append(f'<text x="{x+bw*0.35:.1f}" y="{y0+14}" text-anchor="middle" font-size="8" transform="rotate(-20 {x+bw*0.35:.1f} {y0+14})">{esc(short)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def boxplot(groups, title, ylabel, w=680, h=400):
    """groups: dict label -> list of values"""
    parts, ml, mr, mt, mb = _frame(w, h, title, "", ylabel)
    labels = list(groups.keys())
    allv = [v for vs in groups.values() for v in vs if v is not None]
    if not labels or not allv:
        parts.append('<text x="340" y="200" text-anchor="middle">no groups</text></svg>')
        return "\n".join(parts)
    lo, hi = _num_bounds(allv)
    x0, y0, x1, y1 = _axes(parts, w, h, ml, mr, mt, mb, "", ylabel, xmax=len(labels), ymax=hi, xmin=lo)

    def q(vs, p):
        vs = sorted(vs)
        if not vs:
            return None
        pos = (len(vs) - 1) * p
        a, b = int(math.floor(pos)), int(math.ceil(pos))
        return vs[a] if a == b else vs[a] * (b - pos) + vs[b] * (pos - a)

    ymap = lambda v: y0 - (y0 - y1) * (v - lo) / (hi - lo)
    bw = (x1 - x0) / len(labels)
    for i, lab in enumerate(labels):
        vs = [v for v in groups[lab] if v is not None]
        if not vs:
            continue
        q1, med, q3 = q(vs, .25), q(vs, .5), q(vs, .75)
        iqr = q3 - q1
        wl = max(min(vs), q1 - 1.5 * iqr)
        wh = min(max(vs), q3 + 1.5 * iqr)
        cx = x0 + i * bw + bw / 2
        parts.append(f'<line x1="{cx:.1f}" y1="{ymap(wh):.1f}" x2="{cx:.1f}" y2="{ymap(wl):.1f}" stroke="#333"/>')
        parts.append(f'<rect x="{cx-bw*0.25:.1f}" y="{ymap(q3):.1f}" width="{bw*0.5:.1f}" height="{max(1,ymap(q1)-ymap(q3)):.1f}" fill="{PALETTE[i % len(PALETTE)]}" fill-opacity="0.45" stroke="#333"/>')
        parts.append(f'<line x1="{cx-bw*0.25:.1f}" y1="{ymap(med):.1f}" x2="{cx+bw*0.25:.1f}" y2="{ymap(med):.1f}" stroke="#000" stroke-width="2"/>')
        outl = [v for v in vs if v < wl or v > wh]
        for v in outl[:30]:
            parts.append(f'<circle cx="{cx:.1f}" cy="{ymap(v):.1f}" r="2" fill="#b44a4a"/>')
        short = str(lab)
        if len(short) > 18:
            short = short[:17] + "…"
        parts.append(f'<text x="{cx:.1f}" y="{y0+15}" text-anchor="middle" font-size="8">{esc(short)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def scatter(xs, ys, title, xlabel, ylabel, group_labels=None, w=640, h=400):
    pairs = [(x, y, (group_labels[i] if group_labels else "")) for i, (x, y) in enumerate(zip(xs, ys)) if x is not None and y is not None]
    parts, ml, mr, mt, mb = _frame(w, h, title, xlabel, ylabel)
    if not pairs:
        parts.append('<text x="320" y="200" text-anchor="middle">no paired values</text></svg>')
        return "\n".join(parts)
    xlo, xhi = _num_bounds([p[0] for p in pairs])
    ylo, yhi = _num_bounds([p[1] for p in pairs])
    x0, y0, x1, y1 = _axes(parts, w, h, ml, mr, mt, mb, xlabel, ylabel, xmax=xhi, ymax=yhi, xmin=xlo, ymin=ylo)
    groups = sorted({p[2] for p in pairs})
    gi = {g: i for i, g in enumerate(groups)}
    for x, y, g in pairs:
        px = x0 + (x1 - x0) * (x - xlo) / (xhi - xlo)
        py = y0 - (y0 - y1) * (y - ylo) / (yhi - ylo)
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.6" fill="{PALETTE[gi[g] % len(PALETTE)]}" fill-opacity="0.65"/>')
    if group_labels and len(groups) > 1:
        for g in groups:
            lx = x1 - 120
            ly = mt + 12 + gi[g] * 14
            parts.append(f'<rect x="{lx}" y="{ly-8}" width="10" height="10" fill="{PALETTE[gi[g] % len(PALETTE)]}" fill-opacity="0.7"/>')
            parts.append(f'<text x="{lx+14}" y="{ly}" font-size="9">{esc(str(g)[:16])}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def heatmap(cols, matrix, title, w=None, h=None):
    n = len(cols)
    cell = 42
    w = w or (100 + n * cell)
    h = h or (90 + n * cell)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        f'<text x="{w/2:.0f}" y="18" text-anchor="middle" font-family="Helvetica,Arial" font-size="14" font-weight="bold">{esc(title)}</text>',
    ]

    def color(r):
        if r is None:
            return "#eeeeee"
        r = max(-1, min(1, r))
        if r >= 0:
            t = r
            a = (255, 255, 255)
            b = (47, 111, 179)
        else:
            t = -r
            a = (255, 255, 255)
            b = (180, 74, 74)
        c = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
        return "#%02x%02x%02x" % c

    for i in range(n):
        parts.append(f'<text x="{88}" y="{70 + i*cell + cell*0.6:.0f}" text-anchor="end" font-size="8">{esc(str(cols[i])[:14])}</text>')
    for j in range(n):
        parts.append(f'<text x="{96 + j*cell + cell*0.5:.0f}" y="{62}" text-anchor="start" font-size="8" transform="rotate(-55 {96 + j*cell + cell*0.5:.0f} 62)">{esc(str(cols[j])[:14])}</text>')
    for i in range(n):
        for j in range(n):
            v = matrix[i][j]
            parts.append(f'<rect x="{96 + j*cell}" y="{70 + i*cell}" width="{cell-2}" height="{cell-2}" fill="{color(v)}" stroke="#fff"/>')
            if v is not None:
                parts.append(f'<text x="{96 + j*cell + cell/2 - 1:.0f}" y="{70 + i*cell + cell/2 + 3:.0f}" text-anchor="middle" font-size="7" fill="#111">{v:.2f}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def line(labels, ys, title, xlabel, ylabel, w=640, h=380):
    parts, ml, mr, mt, mb = _frame(w, h, title, xlabel, ylabel)
    ys2 = [y for y in ys if y is not None]
    if not ys2:
        parts.append('<text x="320" y="190" text-anchor="middle">no data</text></svg>')
        return "\n".join(parts)
    lo, hi = _num_bounds(ys2)
    x0, y0, x1, y1 = _axes(parts, w, h, ml, mr, mt, mb, xlabel, ylabel, xmax=len(ys), ymax=hi, xmin=0, ymin=lo)
    pts = []
    for i, y in enumerate(ys):
        if y is None:
            continue
        px = x0 + (x1 - x0) * (i + 0.5) / len(ys)
        py = y0 - (y0 - y1) * (y - lo) / (hi - lo)
        pts.append(f"{px:.1f},{py:.1f}")
    if pts:
        parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#2f6fb3" stroke-width="2"/>')
    parts.append("</svg>")
    return "\n".join(parts)
