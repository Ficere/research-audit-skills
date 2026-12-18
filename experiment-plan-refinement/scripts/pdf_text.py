#!/usr/bin/env python3
"""Best-effort PDF text extraction with a no-dependency fallback.

Strategy order: pdftotext (poppler) -> PyMuPDF (fitz) -> pypdf -> pdfplumber ->
pdfminer -> built-in stream parser. Returns (text, backend). The built-in parser
covers simple text PDFs (FlateDecode streams, Tj/TJ operators, literal/hex
strings); it is NOT a full PDF reader -- image-only or CID-encoded PDFs need OCR
or the harness PDF tools, which the caller should use as documented in SKILL.md.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import zlib
from pathlib import Path


def _run(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=120)
        if r.returncode == 0:
            return r.stdout.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        pass
    return ""


def _decode_pdf_string(raw: bytes) -> str:
    out = []
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if c == 0x5C and i + 1 < n:  # backslash
            j = i + 1
            ch = raw[j]
            if ch in b"nrtbf":
                out.append({0x6E: "\n", 0x72: "\r", 0x74: "\t", 0x62: "", 0x66: ""}[ch])
                i = j + 1
            elif ch in b"()\\":
                out.append(chr(ch))
                i = j + 1
            elif ch == 0x0A:
                i = j + 1
            elif ch == 0x0D:
                i = j + (2 if j + 1 < n and raw[j + 1] == 0x0A else 1)
            elif 0x30 <= ch <= 0x37:
                k = j
                oct_digits = b""
                while k < n and len(oct_digits) < 3 and 0x30 <= raw[k] <= 0x37:
                    oct_digits += bytes([raw[k]])
                    k += 1
                out.append(chr(int(oct_digits, 8)))
                i = k
            else:
                out.append(chr(ch))
                i = j + 1
        elif c == 0x28:  # nested (
            depth, j = 1, i + 1
            buf = bytearray()
            while j < n and depth > 0:
                if raw[j] == 0x5C and j + 1 < n:
                    buf.append(raw[j]); buf.append(raw[j + 1]); j += 2; continue
                if raw[j] == 0x28:
                    depth += 1
                elif raw[j] == 0x29:
                    depth -= 1
                    if depth == 0:
                        break
                buf.append(raw[j]); j += 1
            out.append(_decode_pdf_string(bytes(buf)))
            i = j + 1
        else:
            out.append(chr(c))
            i += 1
    s = "".join(out)
    if s.startswith("\ufeff") or s.startswith("\xfe\xff"):
        try:
            s = s.encode("latin-1", "ignore").decode("utf-16-be", "ignore")
        except Exception:  # noqa: BLE001
            pass
    return s


def _builtin(pdf: bytes) -> str:
    text_blocks: list[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.S):
        data = m.group(1)
        head = pdf[max(0, m.start() - 400):m.start()]
        if b"FlateDecode" in head:
            try:
                data = zlib.decompress(data)
            except Exception:  # noqa: BLE001
                try:
                    data = zlib.decompress(data, -15)
                except Exception:  # noqa: BLE001
                    continue
        if b"BT" not in data and b"Tj" not in data and b"TJ" not in data:
            continue
        # tokenise text operators
        parts: list[str] = []
        pos = 0
        pat = re.compile(rb"\((?:\\.|[^()\\])*\)|<[0-9A-Fa-f\s]+>|T[jJ]|'|\"|T[dD*]|Tm|ET|BT")
        for mm in pat.finditer(data):
            tok = mm.group(0)
            if tok.startswith(b"("):
                parts.append(_decode_pdf_string(tok[1:-1]))
            elif tok.startswith(b"<"):
                hexs = re.sub(rb"\s+", b"", tok[1:-1])
                if len(hexs) % 2:
                    hexs += b"0"
                try:
                    rawb = bytes.fromhex(hexs.decode("ascii"))
                    if rawb[:2] == b"\xfe\xff":
                        parts.append(rawb[2:].decode("utf-16-be", "replace"))
                    else:
                        parts.append(rawb.decode("latin-1", "replace"))
                except Exception:  # noqa: BLE001
                    pass
            elif tok in (b"Td", b"TD", b"T*", b"Tm", b"ET"):
                parts.append("\n")
        txt = "".join(parts)
        txt = re.sub(r"[ \t]+\n", "\n", txt)
        txt = re.sub(r"\n{3,}", "\n\n", txt)
        text_blocks.append(txt)
    txt = "\n".join(text_blocks)
    if len(txt) > 0:
        # quality hint: short strings / no spaces often mean CID glyph noise
        return txt
    return ""


def extract_pdf_text(path: str | Path) -> tuple[str, str]:
    p = Path(path)
    exe = shutil.which("pdftotext")
    if exe:
        txt = _run([exe, "-layout", "-enc", "UTF-8", str(p), "-"])
        if txt.strip():
            return txt, "pdftotext"
    for mod, backend in (("fitz", "pymupdf"), ("pypdf", "pypdf"),
                         ("PyPDF2", "PyPDF2"), ("pdfplumber", "pdfplumber")):
        try:
            if mod == "fitz":
                import fitz  # type: ignore  # noqa: F401
        except Exception:  # noqa: BLE001
            continue
        try:
            if mod == "fitz":
                import fitz  # type: ignore
                doc = fitz.open(str(p))
                txt = "\n".join(page.get_text() for page in doc)
            elif mod in ("pypdf", "PyPDF2"):
                m = __import__(mod)
                r = m.PdfReader(str(p))
                txt = "\n".join((pg.extract_text() or "") for pg in r.pages)
            else:
                import pdfplumber  # type: ignore
                with pdfplumber.open(str(p)) as pdf:
                    txt = "\n".join((pg.extract_text() or "") for pg in pdf.pages)
            if txt and txt.strip():
                return txt, backend
        except Exception:  # noqa: BLE001
            continue
    try:
        raw = p.read_bytes()
        txt = _builtin(raw)
        if txt.strip():
            return txt, "builtin-fallback"
    except Exception:  # noqa: BLE001
        pass
    return "", "none"


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: pdf_text.py FILE.pdf"); raise SystemExit(2)
    t, b = extract_pdf_text(sys.argv[1])
    print(json_out := f"backend={b} chars={len(t)}", file=sys.stderr)  # noqa: F841
    print(t)
