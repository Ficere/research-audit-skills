#!/usr/bin/env python3
"""Deterministic MathML -> LaTeX converter with structure-preserving checks.

Usage:
  python3 mathml_to_latex.py --work /app/work [--formulas /app/work/formulas_raw.json]
  python3 mathml_to_latex.py --check /app/work/equations.json --formulas /app/work/formulas_raw.json

Outputs <work>/equations_auto.json and <work>/equations_auto.md.
Conversion is rule-based over MathML tags (mfrac, msup, msub, msubsup, msqrt,
mroot, mfenced, mtable, munder/mover/munderover, mi/mn/mo/mtext, semantics).
`--check` validates that an authored LaTeX string preserves the source MathML:
  * every MathML leaf token appears in the LaTeX, in source order;
  * structural counts (\\frac, ^{, _{, \\sqrt, \\begin) match;
and prints PASS/FAIL per formula. The validator uses the same functions.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import norm_ws, read_json, write_json  # noqa: E402

GREEK = {
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\epsilon", "ϵ": r"\epsilon",
    "ζ": r"\zeta", "η": r"\eta", "θ": r"\theta", "ϑ": r"\vartheta", "ι": r"\iota", "κ": r"\kappa",
    "λ": r"\lambda", "μ": r"\mu", "µ": r"\mu", "ν": r"\nu", "ξ": r"\xi", "π": r"\pi", "ρ": r"\rho",
    "σ": r"\sigma", "ς": r"\varsigma", "τ": r"\tau", "υ": r"\upsilon", "φ": r"\phi", "ϕ": r"\phi",
    "χ": r"\chi", "ψ": r"\psi", "ω": r"\omega", "Γ": r"\Gamma", "Δ": r"\Delta", "Θ": r"\Theta",
    "Λ": r"\Lambda", "Ξ": r"\Xi", "Π": r"\Pi", "Σ": r"\Sigma", "Φ": r"\Phi", "Ψ": r"\Psi", "Ω": r"\Omega",
    "∂": r"\partial", "∇": r"\nabla", "∞": r"\infty", "ℏ": r"\hbar", "ℓ": r"\ell", "ı": "i", "ȷ": "j",
}

FUNCS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh",
         "tanh", "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf", "det", "dim", "ker",
         "deg", "gcd", "arg", "Pr", "tr"}

MO_MAP = {
    "×": r"\times", "·": r"\cdot", "⋅": r"\cdot", "−": "-", "–": "-", "—": "-", "≤": r"\le", "≥": r"\ge",
    "≦": r"\le", "≧": r"\ge", "≠": r"\ne", "≈": r"\approx", "≡": r"\equiv", "±": r"\pm", "∓": r"\mp",
    "∝": r"\propto", "∞": r"\infty", "→": r"\to", "←": r"\leftarrow", "↔": r"\leftrightarrow",
    "⇒": r"\Rightarrow", "⇔": r"\Leftrightarrow", "∈": r"\in", "∉": r"\notin", "⊂": r"\subset",
    "⊆": r"\subseteq", "∪": r"\cup", "∩": r"\cap", "∑": r"\sum", "∏": r"\prod", "∫": r"\int",
    "∮": r"\oint", "√": r"\surd", "∠": r"\angle", "⊥": r"\perp", "∥": r"\parallel", "∼": r"\sim",
    "≃": r"\simeq", "≅": r"\cong", "≫": r"\gg", "≪": r"\ll", "∘": r"\circ", "∗": "*", "⋅": r"\cdot",
    "∂": r"\partial", "∇": r"\nabla", "′": "'", "″": "''", "…": r"\ldots", "⋯": r"\cdots",
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\epsilon", "λ": r"\lambda",
    "μ": r"\mu", "µ": r"\mu", "π": r"\pi", "ρ": r"\rho", "σ": r"\sigma", "θ": r"\theta", "φ": r"\phi",
    "ψ": r"\psi", "ω": r"\omega", "Δ": r"\Delta", "Σ": r"\Sigma", "Ω": r"\Omega", "∂": r"\partial",
    "−": "-", "-": "-", "*": "*", "/": "/", "+": "+", "=": "=", "<": "<", ">": ">", "!": "!",
    ",": ",", ".": ".", ";": ";", ":": ":", "|": "|", "(": "(", ")": ")", "[": "[", "]": "]",
    "{": r"\{", "}": r"\}", "%": r"\%", "#": r"\#", "&": r"\&", "_": r"\_", "~": r"\sim",
    "'": "'", "?": "?", " ": r"\,", "&InvisibleTimes;": r"\,", "&ApplyFunction;": "", "&InvisibleComma;": "",
    "&DifferentialD;": "d", "&ExponentialE;": "e", "&ImaginaryI;": "i", "&PartialD;": r"\partial",
    "\u2062": "", "\u2061": "", "\u2063": "",
}

MATHML_ENTITIES = {
    "&InvisibleTimes;": "&#x2062;", "&ApplyFunction;": "&#x2061;", "&InvisibleComma;": "&#x2063;",
    "&DifferentialD;": "&#x2146;", "&ExponentialE;": "&#x2147;", "&ImaginaryI;": "&#x2148;",
    "&PartialD;": "&#x2202;", "&CapitalDifferentialD;": "&#x2145;", "&ThinSpace;": "&#x2009;",
    "&MediumSpace;": "&#x205F;", "&NegativeThinSpace;": "&#x200B;", "&NonBreakingSpace;": "&#xA0;",
}


def local(tag: str) -> str:
    return tag.split("}")[-1]


def parse_xml_bytes(data: bytes):
    """Parse XML tolerantly: resolve common MathML named entities first."""
    text = data.decode("utf-8", "replace")
    for k, v in MATHML_ENTITIES.items():
        text = text.replace(k, v)
    try:
        return ET.fromstring(text.encode("utf-8"))
    except ET.ParseError:
        # replace remaining unknown named entities with their literal spelling
        def repl(m):
            name = m.group(1)
            ch = html.unescape(m.group(0))
            return ch if ch != m.group(0) else name
        text = re.sub(r"&([A-Za-z][A-Za-z0-9]+);", repl, text)
        try:
            return ET.fromstring(text.encode("utf-8"))
        except ET.ParseError:
            return None


def _brace(s: str) -> str:
    s = s.strip()
    if not s:
        return "{}"
    return s if len(s) == 1 else "{" + s + "}"


def tex_escape_text(s: str) -> str:
    return s.replace("\\", r"\textbackslash ").replace("_", r"\_").replace("%", r"\%").replace("#", r"\#").replace("&", r"\&")


def convert_mi(s: str, literal: bool = False) -> str:
    """mi -> LaTeX. literal=True is used for sub/superscript labels (max, min -> \\mathrm)."""
    s = (s or "").strip()
    if not s:
        return ""
    if s in GREEK:
        return GREEK[s] + " "
    if s in FUNCS:
        if literal:
            return r"\mathrm{" + s + "}"
        return "\\" + s + " "
    if len(s) == 1:
        if s in MO_MAP:
            return MO_MAP[s]
        if s.isalpha():
            return s
        return s
    out = "".join(GREEK.get(ch, ch) for ch in s)
    if re.fullmatch(r"[A-Za-z]+", out) and out not in FUNCS:
        return r"\mathrm{" + out + "}"
    return out


def _sp(v: str) -> str:
    return v + " " if v.startswith("\\") and v and v[-1].isalpha() else v


def convert_mo(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return ""
    if s in MO_MAP:
        return _sp(MO_MAP[s])
    out = []
    for ch in s:
        out.append(_sp(MO_MAP.get(ch, ch)))
    return "".join(out)


def convert(el, leaves: list, literal: bool = False) -> str:
    name = local(el.tag)
    kids = list(el)
    if name in ("math", "mrow", "mstyle", "mpadded", "merror", "menclose", "maction", "msqrt", "mphantom"):
        if name == "msqrt":
            inner = "".join(convert(k, leaves, literal) for k in kids).strip()
            return r"\sqrt{" + inner + "}"
        inner = "".join(convert(k, leaves, literal) for k in kids)
        if name == "menclose":
            return r"\boxed{" + inner.strip() + "}"
        return inner
    if name == "semantics":
        for k in kids:
            if local(k.tag) not in ("annotation", "annotation-xml"):
                return convert(k, leaves, literal)
        return ""
    if name in ("annotation", "annotation-xml", "mspace", "none"):
        return (el.text or "").strip() if name in ("annotation", "annotation-xml") else ""
    if name == "mi":
        s = (el.text or "").strip()
        if s:
            leaves.append(convert_mi(s, literal))
        return convert_mi(s, literal)
    if name == "mn":
        s = (el.text or "").strip()
        if s:
            leaves.append(s)
        return s
    if name == "mo":
        s = (el.text or "").strip()
        if s:
            leaves.append(convert_mo(s))
        return convert_mo(s)
    if name == "mtext":
        s = (el.text or "").strip()
        if s:
            leaves.append(s)
        return r"\text{" + tex_escape_text(s) + "}"
    if name == "mfrac":
        num = convert(kids[0], leaves, literal) if kids else ""
        den = convert(kids[1], leaves, literal) if len(kids) > 1 else ""
        return r"\frac{" + num.strip() + "}{" + den.strip() + "}"
    if name == "msup":
        base = convert(kids[0], leaves, literal) if kids else ""
        sup = convert(kids[1], leaves, True) if len(kids) > 1 else ""
        if local(kids[0].tag) == "mo" and (kids[0].text or "").strip() in ("'", "′", "″"):
            return base + sup
        return _brace(base) + "^{" + sup.strip() + "}"
    if name == "msub":
        base = convert(kids[0], leaves, literal) if kids else ""
        sub = convert(kids[1], leaves, True) if len(kids) > 1 else ""
        return _brace(base) + "_{" + sub.strip() + "}"
    if name == "msubsup":
        base = convert(kids[0], leaves, literal) if kids else ""
        sub = convert(kids[1], leaves, True) if len(kids) > 1 else ""
        sup = convert(kids[2], leaves, True) if len(kids) > 2 else ""
        return _brace(base) + "_{" + sub.strip() + "}^{" + sup.strip() + "}"
    if name == "mroot":
        base = convert(kids[0], leaves, literal) if kids else ""
        deg = convert(kids[1], leaves, True) if len(kids) > 1 else ""
        return r"\sqrt[" + deg.strip() + "]{" + base.strip() + "}"
    if name == "mfenced":
        op = el.attrib.get("open", "(")
        cl = el.attrib.get("close", ")")
        seps = el.attrib.get("separators", ",")
        sep = seps[0] if seps else ","
        parts = [convert(k, leaves, literal).strip() for k in kids]
        return r"\left" + MO_MAP.get(op, op) + (sep.join(parts)) + r"\right" + MO_MAP.get(cl, cl)
    if name in ("munder", "mover", "munderover"):
        base_el = kids[0] if kids else None
        base = convert(base_el, leaves, literal) if base_el is not None else ""
        base_tag = local(base_el.tag) if base_el is not None else ""
        if name == "munder":
            under = convert(kids[1], leaves, True) if len(kids) > 1 else ""
            if base_tag == "mo" and (base_el.text or "").strip() in ("∑", "∏", "∫", "∪", "∩", "max", "min", "lim"):
                return base + "_{" + under.strip() + "}"
            return r"\underset{" + under.strip() + "}{" + base.strip() + "}"
        if name == "mover":
            over = convert(kids[1], leaves, True) if len(kids) > 1 else ""
            return r"\overset{" + over.strip() + "}{" + base.strip() + "}"
        under = convert(kids[1], leaves, True) if len(kids) > 1 else ""
        over = convert(kids[2], leaves, True) if len(kids) > 2 else ""
        if base_tag == "mo" and (base_el.text or "").strip() in ("∑", "∏", "∫", "∪", "∩"):
            return base + "_{" + under.strip() + "}^{" + over.strip() + "}"
        return r"\overset{" + over.strip() + "}{" + r"\underset{" + under.strip() + "}{" + base.strip() + "}}"
    if name == "mtable":
        rows = []
        for tr in kids:
            if local(tr.tag) not in ("mtr", "mlabeledtr"):
                continue
            cells = [convert(td, leaves, literal).strip() for td in tr if local(td.tag) in ("mtd", "mlabeledtr")]
            rows.append(" & ".join(cells))
        body = r" \\ ".join(rows)
        return r"\begin{aligned} " + body + r" \end{aligned}"
    if name in ("mtr", "mtd", "mlabeledtr"):
        return "".join(convert(k, leaves, literal) for k in kids)
    # unknown: recurse
    return "".join(convert(k, leaves, literal) for k in kids)


def symbol_atoms(math_el) -> list:
    """Variable-like symbols from MathML, combining msub/msubsup mi bases (K_m, V_max).

    Function names, numbers, operators and mtext are ignored. msup on an mi keeps
    the base symbol only (x^2 -> x). Order of first appearance is preserved.
    """
    out: list = []

    def norm(s):
        return norm_ws(s)

    def add(name):
        name = (name or "").strip()
        if not name or name in FUNCS:
            return
        if name not in out:
            out.append(name)

    def walk(el):
        name = local(el.tag)
        kids = list(el)
        if name in ("msub", "msubsup") and kids:
            base = kids[0]
            if local(base.tag) == "mi" and norm(base.text or ""):
                sub_el = kids[1]
                if local(sub_el.tag) in ("mi", "mn", "mo", "mtext"):
                    sub = norm("".join(sub_el.itertext()))
                    if sub:
                        add(norm(base.text or "") + "_" + sub)
                        return
        if name == "msup" and kids:
            base = kids[0]
            if local(base.tag) == "mi" and norm(base.text or ""):
                add(norm(base.text or ""))
                return
        if name == "mi":
            add(norm(el.text or ""))
            return
        if name in ("annotation", "annotation-xml", "mtext", "mn", "mo", "mspace"):
            return
        for k in kids:
            walk(k)

    walk(math_el)
    return out


def convert_math(math_el) -> dict:
    leaves: list = []
    latex = convert(math_el, leaves)
    latex = norm_ws(latex)
    text = norm_ws("".join(math_el.itertext()))
    return {
        "latex": latex,
        "leaves": [leaf for leaf in leaves if leaf],
        "plain": text,
        "stats": latex_stats(latex),
    }


def latex_stats(latex: str) -> dict:
    s = latex or ""
    return {
        "frac": len(re.findall(r"\\frac\b", s)),
        "sup": len(re.findall(r"\^", s)),
        "sub": len(re.findall(r"_", s)),
        "sqrt": len(re.findall(r"\\sqrt\b", s)),
        "begin": len(re.findall(r"\\begin\{", s)),
    }


def mathml_stats(math_el) -> dict:
    counts = {"mfrac": 0, "msup": 0, "msub": 0, "msubsup": 0, "msqrt": 0, "mroot": 0, "mtable": 0,
              "munder": 0, "mover": 0, "munderover": 0, "mfenced": 0}
    for el in math_el.iter():
        n = local(el.tag)
        if n in counts:
            counts[n] += 1
    stats = {
        "frac": counts["mfrac"],
        "sup": counts["msup"] + counts["msubsup"] + counts["mover"],
        "sub": counts["msub"] + counts["msubsup"] + counts["munder"],
        "sqrt": counts["msqrt"] + counts["mroot"],
        "begin": counts["mtable"],
    }
    return {"expected": stats, "raw": counts}


def strip_latex_noise(latex: str) -> str:
    s = latex or ""
    s = s.replace(r"\left", "").replace(r"\right", "")
    s = s.replace("~", " ").replace(r"\,", " ").replace(r"\;", " ").replace(r"\!", "")
    s = re.sub(r"\s+", "", s)
    return s


def leaf_preserved(leaf: str, latex: str) -> bool:
    """Check leaf fragment (after normalisation) is present in LaTeX."""
    ln = strip_latex_noise(leaf)
    if not ln:
        return True
    ls = strip_latex_noise(latex)
    if ln in ls:
        return True
    for wrapper in (r"\mathrm{", r"\text{", r"\operatorname{"):
        if ln.startswith(wrapper) and ln.endswith("}"):
            plain = ln[len(wrapper):-1]
            if plain and plain in ls:
                return True
    # tolerant: number/identifier possibly wrapped in braces or \mathrm
    if re.fullmatch(r"[A-Za-z0-9.]+", ln):
        if re.search(r"(?<![A-Za-z0-9.])" + re.escape(ln) + r"(?![A-Za-z0-9.])", ls) is not None:
            return True
        # adjacent single-letter variables (e.g. RT for R*T) are legitimate LaTeX
        if len(ln) <= 2:
            return ln in ls
        return False
    return False


def semantic_check(latex_author: str, latex_auto: str) -> dict:
    """Evaluate both LaTeX RHS numerically with fixed placeholder variable values.

    Catches precedence/structure errors that leaf-count checks miss
    (e.g. \\frac{a b}{c} + d vs \\frac{a b}{c + d}). If the two LaTeX strings
    tokenize variables differently (e.g. "RT" vs "R \\cdot T"), the check is
    not_comparable and structural checks alone apply. Returns status
    equal | different | not_comparable.
    """
    try:
        from verify_numbers import latex_to_python, safe_eval, _strip_lhs, FUNCS, CONSTS
        import re as _re

        names_needed = set()

        def _py(latex):
            return _strip_lhs(latex_to_python(latex))

        def _names(py):
            return set(_re.findall(r"(?<![A-Za-z0-9_])([A-Za-z][A-Za-z0-9_]*)", py)) - set(FUNCS) - set(CONSTS)

        py_a = _py(latex_author)
        py_b = _py(latex_auto)
        names_a = _names(py_a)
        names_b = _names(py_b)
        if names_a != names_b:
            return {"status": "not_comparable",
                    "detail": "variable tokens differ between authored and auto LaTeX: "
                              f"{sorted(names_a)} vs {sorted(names_b)}"}
        env = {}
        for k in sorted(names_b):
            env[k] = 1.3 + 0.7 * (sum(ord(c) for c in k) % 17)
            names_needed.add(k)
        va = safe_eval(py_a, env)
        vb = safe_eval(py_b, env)
        denom = max(abs(va), abs(vb), 1e-300)
        if abs(va - vb) / denom <= 1e-9:
            return {"status": "equal", "author_value": va, "auto_value": vb}
        return {"status": "different", "author_value": va, "auto_value": vb,
                "detail": "authored LaTeX and the source MathML conversion evaluate differently under the same variables"}
    except Exception as exc:  # conversion unsupported -> not comparable, structural checks still apply
        return {"status": "not_comparable", "detail": str(exc)}


def check_latex_vs_mathml(latex: str, math_el) -> dict:
    auto = convert_math(math_el)
    leaves = auto["leaves"]
    expected = mathml_stats(math_el)["expected"]
    got = latex_stats(latex)
    errors = []
    missing_leaves = [lf for lf in leaves if not leaf_preserved(lf, latex)]
    if missing_leaves:
        errors.append("missing leaf tokens: " + ", ".join(missing_leaves[:8]))
    for key in ("frac", "sqrt", "begin"):
        if got[key] != expected[key]:
            errors.append(f"{key} count {got[key]} != source {expected[key]}")
    if got["sup"] < expected["sup"]:
        errors.append(f"sup count {got['sup']} < source {expected['sup']}")
    if got["sub"] < expected["sub"]:
        errors.append(f"sub count {got['sub']} < source {expected['sub']}")
    # order check for leaves whose LaTeX is symbolic: check increasing positions
    pos = -1
    order_bad = []
    ls = strip_latex_noise(latex)
    for lf in leaves:
        ln = strip_latex_noise(lf)
        if not ln:
            continue
        idx = ls.find(ln, pos + 1)
        if idx == -1:
            idx = ls.find(ln)
        if idx == -1:
            continue
        if idx < pos:
            order_bad.append(lf)
        else:
            pos = idx
    if order_bad:
        errors.append("leaf order differs from source for: " + ", ".join(order_bad[:6]))
    sem = semantic_check(latex, auto["latex"])
    if sem.get("status") == "different":
        errors.append("semantic check: " + sem.get("detail", "expression evaluates differently from source conversion"))
    return {
        "ok": not errors,
        "errors": errors,
        "expected_stats": expected,
        "latex_stats": got,
        "auto_latex": auto["latex"],
        "leaves": leaves,
        "semantic": sem,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--formulas", default=None)
    ap.add_argument("--check", default=None, help="equations.json to check against formulas_raw")
    args = ap.parse_args()
    work = Path(args.work)
    formulas_path = Path(args.formulas) if args.formulas else work / "formulas_raw.json"
    raw = read_json(formulas_path, default={"formulas": []})
    if args.check:
        eqs = read_json(args.check, default={"equations": []})
        by_id = {f["formula_id"]: f for f in raw.get("formulas", [])}
        results = []
        for eq in eqs.get("equations", []):
            fid = eq.get("formula_id")
            src = by_id.get(fid)
            if not src:
                results.append({"formula_id": fid, "ok": False, "errors": ["formula_id not found in source formulas"]})
                continue
            root = parse_xml_bytes(src["mathml"].encode("utf-8"))
            if root is None:
                results.append({"formula_id": fid, "ok": False, "errors": ["source mathml unparsable"]})
                continue
            res = check_latex_vs_mathml(eq.get("latex", ""), root)
            results.append({"formula_id": fid, "ok": res["ok"], "errors": res["errors"], "auto_latex": res["auto_latex"]})
        n_fail = sum(1 for r in results if not r["ok"])
        for r in results:
            print(("PASS" if r["ok"] else "FAIL"), r["formula_id"], "; ".join(r["errors"]))
        print(f"RESULT: {'PASS' if n_fail == 0 else 'FAIL'} ({len(results) - n_fail}/{len(results)} formulas preserve source structure)")
        return 0 if n_fail == 0 else 1
    out = []
    for f in raw.get("formulas", []):
        root = parse_xml_bytes(f["mathml"].encode("utf-8"))
        if root is None:
            out.append({**f, "latex": "", "leaves": [], "stats": {}, "convert_status": "unparsable"})
            continue
        conv = convert_math(root)
        out.append({
            "formula_id": f["formula_id"],
            "source_file": f.get("source_file"),
            "source_ref": f.get("source_ref"),
            "mathml": f["mathml"],
            "latex": conv["latex"],
            "leaves": conv["leaves"],
            "plain": conv["plain"],
            "stats": conv["stats"],
            "expected_stats": mathml_stats(root)["expected"],
            "convert_status": "ok",
            "context": f.get("context", ""),
        })
    doc = {"generated_at": raw.get("generated_at"), "count": len(out), "equations": out}
    write_json(work / "equations_auto.json", doc)
    lines = ["# Auto-converted formulas (from MathML)", ""]
    for eq in out:
        lines.append(f"## {eq['formula_id']}  ({eq['source_ref']})")
        lines.append("")
        lines.append("```latex")
        lines.append(eq["latex"] or "(conversion failed)")
        lines.append("```")
        lines.append("")
        if eq.get("context"):
            lines.append("context: " + eq["context"])
            lines.append("")
    (work / "equations_auto.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"CONVERTED: {len(out)} formulas -> {work / 'equations_auto.json'}")
    for eq in out[:50]:
        print(f"  {eq['formula_id']}: {eq['latex'][:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
