# Examples (synthetic, not benchmark answers)

- `synthetic_case/`: a small synthetic input built by `scripts/selfcheck.py` — Crossref-style
  backward snapshot, EuropePMC-style query export, arXiv preprint, CSV duplicate. DOIs use the
  reserved test prefix `10.5555/`; titles/authors are invented. **Not a real or official case.**
- `example_output/`: the files the skill actually produced for `synthetic_case`
  (`case_id = SYN-CITE-01`), including the contract-mapped copies under `citations/`.

Reproduce:

```bash
python3 scripts/selfcheck.py --work work
# or, step by step, with synthetic_case/ as /input:
python3 scripts/run_all.py --input examples/synthetic_case --work /tmp/cite-work --output /tmp/cite-out
```

What it demonstrates: 2-hop backward (references of references) and 2-hop forward (citers of citers)
expansion, version merge of a journal paper with its arXiv preprint, two same-title/different-author
records kept separate as an ambiguity, a retracted forward citer, bibliographic coupling + co-citation
related discovery for two parallel works, an excluded undirected link field, and two explained paths
(forward-chain and mixed-chain).
