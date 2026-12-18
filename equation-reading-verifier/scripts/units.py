#!/usr/bin/env python3
"""Tiny unit-dimension engine (base: m, g, s, mol, K, A, cd) for numeric checks.

parse_unit("µmol/L/min") -> (dims, factor, atoms)
Dims are dicts over base symbols {'m','g','s','mol','K','A','cd'}; factor converts
the value to those bases. Unknown atoms raise UnitError (reported, never guessed).
"""
from __future__ import annotations

import re

# unit atom -> (dims, factor to base m/g/s/mol/K/A/cd)
UNITS = {
    # base
    "m": ({"m": 1}, 1.0), "g": ({"g": 1}, 1.0), "s": ({"s": 1}, 1.0),
    "mol": ({"mol": 1}, 1.0), "K": ({"K": 1}, 1.0), "A": ({"A": 1}, 1.0), "cd": ({"cd": 1}, 1.0),
    "rad": ({}, 1.0), "sr": ({}, 1.0), "count": ({}, 1.0), "M": ({"mol": 1, "m": -3}, 1000.0),
    "%": ({}, 1.0), "ppm": ({}, 1.0), "ppb": ({}, 1.0),
    # derived
    "L": ({"m": 3}, 0.001), "l": ({"m": 3}, 0.001),
    "min": ({"s": 1}, 60.0), "h": ({"s": 1}, 3600.0), "d": ({"s": 1}, 86400.0), "yr": ({"s": 1}, 31557600.0),
    "N": ({"m": 1, "g": 1, "s": -2}, 1000.0), "J": ({"m": 2, "g": 1, "s": -2}, 1000.0),
    "Pa": ({"m": -1, "g": 1, "s": -2}, 1000.0), "W": ({"m": 2, "g": 1, "s": -3}, 1000.0),
    "Hz": ({"s": -1}, 1.0), "C": ({"s": 1, "A": 1}, 1.0),
    "V": ({"m": 2, "g": 1, "s": -3, "A": -1}, 1000.0), "F": ({"m": -2, "g": -1, "s": 4, "A": 2}, 0.001),
    "Ohm": ({"m": 2, "g": 1, "s": -3, "A": -2}, 1000.0), "ohm": ({"m": 2, "g": 1, "s": -3, "A": -2}, 1000.0),
    "S": ({"m": -2, "g": -1, "s": 3, "A": 2}, 0.001),
    "bar": ({"m": -1, "g": 1, "s": -2}, 1e8), "atm": ({"m": -1, "g": 1, "s": -2}, 1.01325e8),
    "eV": ({"m": 2, "g": 1, "s": -2}, 1.602176634e-16),
    "Da": ({"g": 1}, 1.66053906660e-24), "amu": ({"g": 1}, 1.66053906660e-24),
    "angstrom": ({"m": 1}, 1e-10), "Aang": ({"m": 1}, 1e-10),
    "rpm": ({"s": -1}, 1.0 / 60.0 * 6.283185307179586),
    "M-1": ({"mol": -1, "m": 3}, 0.001),
}
PREFIXES = [("da", 1e1), ("Y", 1e24), ("Z", 1e21), ("E", 1e18), ("P", 1e15), ("T", 1e12), ("G", 1e9),
            ("M", 1e6), ("k", 1e3), ("h", 1e2), ("d", 1e-1), ("c", 1e-2), ("m", 1e-3), ("u", 1e-6),
            ("µ", 1e-6), ("n", 1e-9), ("p", 1e-12), ("f", 1e-15), ("a", 1e-18)]


class UnitError(ValueError):
    pass


def _lookup(atom: str):
    if atom in UNITS:
        return UNITS[atom]
    for pref, mult in PREFIXES:
        if atom.startswith(pref) and len(atom) > len(pref):
            rest = atom[len(pref):]
            if rest in UNITS:
                dims, fac = UNITS[rest]
                return dims, fac * mult
    if atom == "Å":
        return {"m": 1}, 1e-10
    return None


def parse_unit(text: str):
    s = (text or "").strip()
    if not s:
        raise UnitError("empty unit")
    s = s.replace("×", "*").replace("·", "*").replace("⋅", "*").replace("−", "-").replace("–", "-")
    s = s.replace("μ", "µ").replace("Å", "angstrom").replace("Ω", "Ohm").replace("°C", "K")
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"\s*\*\s*", "*", s)
    s = re.sub(r"\s+", "*", s.strip())
    # exponents written without caret: cm-1, L2, s-1, m2
    s = re.sub(r"(?<=[A-Za-zµ])([+-]?\d+(?:\.\d+)?)", r"^\1", s)
    # split into tokens
    tokens = re.findall(r"([*/]?)([A-Za-zµ%]+)(?:\^([+-]?\d+(?:\.\d+)?))?", s)
    if not tokens:
        raise UnitError(f"cannot parse unit {text!r}")
    dims: dict = {}
    factor = 1.0
    invert = False
    atoms = []
    for sep, atom, exp in tokens:
        if sep == "/":
            invert = True
        elif sep == "*":
            invert = False
        look = _lookup(atom)
        if look is None:
            raise UnitError(f"unknown unit atom {atom!r} in {text!r}")
        d, f = look
        e = float(exp) if exp else 1.0
        if invert:
            e = -e
        for k, v in d.items():
            dims[k] = dims.get(k, 0) + v * e
        dims = {k: v for k, v in dims.items() if abs(v) > 1e-12}
        factor *= f ** e
        atoms.append(f"{atom}^{e:g}")
    return dims, factor, atoms


def compare_units(derived_unit: str, claimed_unit: str):
    """Return dict status ok|mismatch|unverifiable, dims, factor ratio."""
    try:
        d_dims, d_fac, d_atoms = parse_unit(derived_unit)
        c_dims, c_fac, c_atoms = parse_unit(claimed_unit)
    except UnitError as exc:
        return {"status": "unverifiable", "reason": str(exc)}
    if d_dims != c_dims:
        return {"status": "mismatch", "reason": "dimensions differ",
                "derived_dims": d_dims, "claimed_dims": c_dims,
                "derived_atoms": d_atoms, "claimed_atoms": c_atoms}
    return {"status": "ok", "derived_dims": d_dims, "claimed_dims": c_dims,
            "derived_factor": d_fac, "claimed_factor": c_fac,
            "claimed_to_derived_factor": c_fac / d_fac if d_fac else None,
            "derived_atoms": d_atoms, "claimed_atoms": c_atoms}
