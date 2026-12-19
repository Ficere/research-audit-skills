# Synthetic case (self-check fixture)

Self-created **synthetic** inputs to exercise the presentation skill. Not one of the formal
organizer cases; no prepared formal answer.

- `materials/paper.txt` — synthetic paper text; `selfcheck.py` converts it to
  `materials/paper.pdf` at runtime (binaries are not shipped in the skill package).
- `template.pptx` and `starting_deck.pptx` — **generated at runtime** by `selfcheck.py` with
  python-pptx (default master with `Title Slide`, `Title and Content`, `Two Content`
  layouts; starting deck has 3 slides to test adapt mode). They are not stored here because
  the submission package only accepts text resources.
- `case.json` — audience, 8-minute / 5-slide target, template/starting-deck hints, rules,
  constraints and output_contract.
- `deck_plan.synthetic.json` — synthetic deck plan used by `selfcheck.py` only (5 slides:
  title, content, two-content, limitations, closing; verbatim quotes from the synthetic paper).
