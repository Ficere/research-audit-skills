#!/usr/bin/env python3
"""Deterministic numeric substitution checks for LaTeX formulas.

Usage: python3 verify_numbers.py --work /app/work

Reads <work>/numeric_checks.json:
  {"checks": [{
      "id": "N1", "formula_id": "eq1",
      "latex": "v = \\frac{V_{max}[S]}{K_m+[S]}",        # optional, converted to Python
      "expression": "V_max*S/(K_m+S)",                  # preferred explicit expression
      "variables": {"V_max": {"value": 10, "unit": "µmol/min"},
                    "S": {"value": 3, "unit": "mM"},
                    "K_m": {"value": 2, "unit": "mM"}},
      "derived_unit": "µmol/min",                       # unit of the computed value
      "claimed_result": 6.0, "claimed_unit": "µmol/min",
      "rel_tol": 0.005 }]}
Writes <work>/numeric_results.json with evaluated value, relative error, unit check
(ok / mismatch / unverifiable / not_provided), order-of-magnitude diagnosis and
verdict (pass / pass_value_only / value_mismatch / unit_mismatch / error).
The validator re-runs these checks; authored `verified` flags are ignored.
"""
from __future__ import annotations

import argparse
import ast
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import read_json, write_json  # noqa: E402
from units import UnitError, compare_units  # noqa: E402

FUNCS = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos,
    "atan": math.atan, "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "exp": math.exp, "log": math.log, "ln": math.log, "log10": math.log10, "log2": math.log2,
    "sqrt": math.sqrt, "abs": abs, "max": max, "min": min, "pow": pow,
}
CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
GREEK_NAMES = {
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta",
    "iota", "kappa", "lambda", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "upsilon", "phi",
    "varphi", "chi", "psi", "omega", "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma",
    "Upsilon", "Phi", "Psi", "Omega",
}


class ExprError(ValueError):
    pass


def _read_group(s: str, i: int):
    """s[i] must be '{'; return (content, index after closing brace)."""
    if i >= len(s) or s[i] != "{":
        raise ExprError("expected '{'")
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "\\":
            continue
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
    raise ExprError("unbalanced braces")


def _read_arg(s: str, i: int):
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s):
        raise ExprError("missing argument")
    if s[i] == "{":
        return _read_group(s, i)
    if s[i] == "\\":
        m = re.match(r"\\[A-Za-z]+", s[i:])
        if m:
            return m.group(0), i + len(m.group(0))
    if s[i] == "(":
        depth = 0
        for j in range(i, len(s)):
            if s[j] == "(":
                depth += 1
            elif s[j] == ")":
                depth -= 1
                if depth == 0:
                    return s[i:j + 1], j + 1
    return s[i], i + 1


def _replace_cmd(s: str, cmd: str, nargs: int, builder):
    out = s
    guard = 0
    while cmd in out and guard < 200:
        guard += 1
        i = out.find(cmd)
        j = i + len(cmd)
        args = []
        try:
            for _ in range(nargs):
                a, j = _read_arg(out, j)
                args.append(a)
        except ExprError:
            break
        out = out[:i] + builder(*args) + out[j:]
    return out


def latex_to_python(latex: str) -> str:
    s = (latex or "").strip()
    if not s:
        raise ExprError("empty latex")
    s = s.replace("−", "-").replace("–", "-").replace("×", r"\times ").replace("·", r"\cdot ")
    s = s.replace(r"\left", "").replace(r"\right", "")
    s = s.replace(r"\\,", "").replace(r"\;", "").replace(r"\!", "").replace(r"\:", "").replace(r"\ ", "")
    s = re.sub(r"\\quad|\\qquad", " ", s)
    s = s.replace(r"\displaystyle", "")
    # implicit multiplication before a command: A\exp(x) -> A*\exp(x), 2\frac -> 2*\frac
    # (never before binary-operator / relation commands such as \cdot, \times, \le)
    _NO_IMPL = (r"(?!(?:cdot|times|div|ast|pm|mp|le|ge|leq|geq|ne|neq|approx|equiv|sim|to|in|notin|"
                r"subset|subseteq|cup|cap|sum|prod|int|iint|oint|partial|nabla|infty|quad|qquad|"
                r"left|right|cdotp|bullet|circ|odot|otimes)\b)")
    s = re.sub(r"(?<=[A-Za-z0-9_)\]}])\s*\\" + _NO_IMPL + r"(?=[A-Za-z])", r"*\\", s)
    # unwrap formatting commands
    for cmd in (r"\mathrm", r"\text", r"\operatorname", r"\mathit", r"\mathbf", r"\mathsf", r"\mathcal"):
        s = _replace_cmd(s, cmd, 1, lambda x: x)
    # fractions and roots
    s = _replace_cmd(s, r"\frac", 2, lambda a, b: f"(({a})/({b}))")
    s = _replace_cmd(s, r"\dfrac", 2, lambda a, b: f"(({a})/({b}))")
    s = _replace_cmd(s, r"\sqrt", 1, lambda a: f"sqrt({a})")
    s = re.sub(r"\\sqrt\[([^\]]+)\]\{([^{}]*)\}", lambda m: f"(({m.group(2)})**(1/({m.group(1)})))", s)
    # operators
    for cmd, rep in ((r"\times", "*"), (r"\cdot", "*"), (r"\div", "/"), (r"\ast", "*")):
        s = s.replace(cmd, rep)
    # named functions / constants
    for name in ("sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh",
                 "exp", "ln", "log10", "log2", "log", "max", "min"):
        s = s.replace("\\" + name, name)
    for name in sorted(GREEK_NAMES, key=len, reverse=True):
        s = s.replace("\\" + name, name)
    s = s.replace(r"\pi", "pi")
    s = s.replace(r"\%", "/100")
    # remove leftover unknown commands
    bad = re.findall(r"\\[A-Za-z]+", s)
    if bad:
        raise ExprError("unsupported LaTeX command(s): " + ", ".join(sorted(set(bad))))
    # sub/superscripts
    s = re.sub(r"\^\{([^{}]*)\}", r"**(\1)", s)
    s = re.sub(r"\^\(([^()]*)\)", r"**(\1)", s)
    s = re.sub(r"\^([A-Za-z0-9.]+)", r"**\1", s)
    s = re.sub(r"_\{([^{}]*)\}", r"_\1", s)
    s = s.replace("[", "(").replace("]", ")")  # [S] concentration notation -> (S)
    s = s.replace("{", "").replace("}", "")
    s = re.sub(r"\s+", "", s)
    return s


def _strip_lhs(expr: str) -> str:
    # take RHS of a top-level single '=' (not <=, >=, !=, ==)
    depth = 0
    for i, ch in enumerate(expr):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "=" and depth == 0:
            prev = expr[i - 1] if i > 0 else ""
            nxt = expr[i + 1] if i + 1 < len(expr) else ""
            if prev in "<>!=" or nxt == "=":
                continue
            return expr[i + 1:]
    return expr


_ALLOWED_NODES = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Call, ast.Name, ast.Constant,
                  ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd,
                  ast.Mod, ast.Tuple)


def safe_eval(expr: str, env: dict) -> float:
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ExprError(f"cannot parse expression {expr!r}: {exc}")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise ExprError(f"unsupported syntax: {type(node).__name__}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCS:
                raise ExprError("only whitelisted math functions are allowed")
        if isinstance(node, ast.Name) and node.id not in env and node.id not in FUNCS and node.id not in CONSTS:
            raise ExprError(f"unknown variable {node.id!r}")
    local_env = {}
    local_env.update(CONSTS)
    local_env.update(FUNCS)
    local_env.update(env)
    try:
        val = eval(compile(tree, "<expr>", "eval"), {"__builtins__": {}}, local_env)  # noqa: S307
    except Exception as exc:
        raise ExprError(f"evaluation failed: {exc}")
    if isinstance(val, complex):
        raise ExprError("complex result not supported")
    return float(val)


def _num(x):
    if x is None:
        return None
    if isinstance(x, bool):
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def verify_one(chk: dict) -> dict:
    out = {
        "id": chk.get("id") or chk.get("check_id") or "N?",
        "formula_id": chk.get("formula_id"),
        "variables": chk.get("variables", {}),
        "claimed_result": _num(chk.get("claimed_result")),
        "claimed_unit": chk.get("claimed_unit"),
        "derived_unit": chk.get("derived_unit"),
        "expression_used": "",
        "evaluated": None,
        "rel_error": None,
        "unit_check": {"status": "not_provided"},
        "verdict": "error",
        "messages": [],
    }
    expr_py = ""
    try:
        if chk.get("expression"):
            expr_py = str(chk["expression"])
            out["expression_source"] = "expression"
        elif chk.get("latex"):
            expr_py = latex_to_python(str(chk["latex"]))
            out["expression_source"] = "latex"
        else:
            raise ExprError("neither expression nor latex provided")
        expr_py = _strip_lhs(expr_py)
        out["expression_used"] = expr_py
        env = {}
        for k, v in (chk.get("variables") or {}).items():
            if isinstance(v, dict):
                val = _num(v.get("value"))
                if val is None:
                    raise ExprError(f"variable {k} has no numeric value")
                env[k] = val
            else:
                env[k] = _num(v)
        out["evaluated"] = safe_eval(expr_py, env)
    except ExprError as exc:
        out["messages"].append(str(exc))
        out["verdict"] = "error"
        return out
    except Exception as exc:  # pragma: no cover
        out["messages"].append(f"error: {exc}")
        return out

    claimed = out["claimed_result"]
    tol = _num(chk.get("rel_tol"))
    tol = 0.005 if tol is None else tol
    val = out["evaluated"]
    if claimed is None:
        out["verdict"] = "unverifiable"
        out["messages"].append("claimed_result missing; cannot compare")
        return out
    denom = max(abs(val), abs(claimed), 1e-300)
    rel_err = abs(val - claimed) / denom
    out["rel_error"] = rel_err
    out["rel_tol"] = tol
    value_ok = rel_err <= tol or abs(val - claimed) <= 1e-12

    # unit check
    derived_unit = chk.get("derived_unit") or chk.get("result_unit")
    claimed_unit = chk.get("claimed_unit")
    unit_res = {"status": "not_provided"}
    if derived_unit and claimed_unit:
        u = compare_units(derived_unit, claimed_unit)
        if u.get("status") == "ok":
            conv = u["claimed_to_derived_factor"]
            claim_in_derived = claimed * conv
            u_rel = abs(val - claim_in_derived) / max(abs(val), abs(claim_in_derived), 1e-300)
            u["claim_in_derived_units"] = claim_in_derived
            u["rel_error_after_conversion"] = u_rel
            if u_rel <= tol or abs(val - claim_in_derived) <= 1e-12:
                u["status"] = "ok"
            else:
                ratio = val / claim_in_derived if claim_in_derived else None
                lvl = None
                if ratio and ratio > 0:
                    lvl = round(math.log10(ratio))
                    if abs(math.log10(ratio) - lvl) > 0.08:
                        lvl = None
                u["status"] = "mismatch"
                u["reason"] = "value differs after unit conversion"
                if lvl:
                    u["order_of_magnitude_factor"] = 10 ** lvl
                    out["messages"].append(
                        f"order-of-magnitude mismatch: computed/claim_in_derived_units = {ratio:.3g} (~10^{lvl})")
        unit_res = u
    out["unit_check"] = unit_res

    if unit_res["status"] == "mismatch":
        out["verdict"] = "unit_mismatch"
        if unit_res.get("reason") == "dimensions differ":
            out["messages"].append("unit dimensions differ: derived "
                                   f"{unit_res.get('derived_dims')} vs claimed {unit_res.get('claimed_dims')}")
        out["numeric_value_ok"] = value_ok
        return out
    if value_ok:
        if unit_res["status"] in ("ok", "not_provided"):
            out["verdict"] = "pass"
        else:
            out["verdict"] = "pass_value_only"
            if unit_res["status"] == "unverifiable":
                out["messages"].append("unit unverifiable: " + str(unit_res.get("reason")))
    else:
        out["verdict"] = "value_mismatch"
        ratio = (val / claimed) if claimed else None
        if ratio and ratio > 0:
            lvl = round(math.log10(ratio))
            if abs(math.log10(ratio) - lvl) < 0.08 and lvl != 0:
                out["order_of_magnitude_factor"] = 10 ** lvl
                out["messages"].append(f"order-of-magnitude mismatch: factor ~10^{lvl}")
        out["messages"].append(f"computed {val:.6g} vs claimed {claimed:.6g} (rel err {rel_err:.3g} > tol {tol:g})")
    return out


def run_checks(checks: list) -> dict:
    results = [verify_one(c) for c in checks]
    counts: dict = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    return {
        "count": len(results),
        "counts": counts,
        "all_pass": all(r["verdict"] == "pass" for r in results) if results else False,
        "checks": results,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--input-file", default=None)
    args = ap.parse_args()
    work = Path(args.work)
    path = Path(args.input_file) if args.input_file else work / "numeric_checks.json"
    data = read_json(path, default=None)
    if data is None:
        write_json(work / "numeric_results.json", {"count": 0, "counts": {}, "all_pass": False, "checks": [],
                                                   "note": "numeric_checks.json not found"})
        print("NO_CHECKS: numeric_checks.json not found")
        return 0
    checks = data.get("checks", []) if isinstance(data, dict) else data
    res = run_checks(checks if isinstance(checks, list) else [])
    write_json(work / "numeric_results.json", res)
    print(f"NUMERIC_CHECKS: {res['count']} | counts={res['counts']}")
    for r in res["checks"]:
        print(f"  {r['id']} [{r['formula_id']}] verdict={r['verdict']} evaluated={r['evaluated']} "
              f"claimed={r['claimed_result']} unit={r['unit_check'].get('status')}")
        for m in r["messages"]:
            print("     -", m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
