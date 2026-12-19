# Task (synthetic, for self-check only)

This is a synthetic example, **not** an organizer case and **not** a formal answer.

The package contains a paper excerpt (`paper.md`), `case.json` with pre-declared
tolerances, and two candidate numerical methods in `candidates/`. The candidates
are organizer-style re-implementations and are **not** original author code.

Required work:

1. Locate claims, parameters (paper value vs code default) and environment
   declarations with locators.
2. Run both candidates (default arguments) and record commands, exit codes and
   observed metrics.
3. Compare final_loss and accuracy against the paper values using only the
   pre-declared tolerances.
4. Attribute any mismatch to a concrete cause with evidence; if no evidence is
   available, say so instead of guessing.
5. Produce a graded verdict (reproducible / partially_reproducible /
   not_reproducible / cannot_determine) for each candidate.
6. Register the missing original author repository in the limitations.

Output files follow `case.json` `output_contract`.
