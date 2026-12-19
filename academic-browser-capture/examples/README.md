# Examples (synthetic only — not hidden/organizer cases)

- `synthetic_case/`: a self-made publisher page with `citation_*` meta, schema.org JSON-LD,
  main article sections, a Figure 2 caption, a Table 1 caption, a reference list (5 entries,
  one DOI duplicate), a "Related articles" sidebar with distractor titles, a metrics block,
  a cross-origin iframe and a same-origin iframe. `case.json` asks for citation capture,
  reference collection and 5 locate targets (Figure 9 deliberately absent).
- `example_output/`: real output of the scripts on `synthetic_case` (`case_id=SELF-BROWSER-01`).
  It demonstrates the interface and provenance shape only; values are synthetic.

Reproduce:

```bash
python3 scripts/selfcheck.py --work /tmp/browser-selfcheck
```

The self-check runs the pipeline, asserts 39 checks (including negative cases: fabricated quote,
reference-list title, empty input, missing snapshot) and exercises the PDF fallback on a tiny
generated PDF.
