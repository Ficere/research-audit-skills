# Synthetic task — verify research claims against the literature (not a hidden organizer case)

Read `claims-to-verify.json` (claims are questions, not facts) and the two source texts.
For each claim, split compound claims into independently verifiable atoms; preserve comparator,
direction, negation, significance, quantities and scope. For each atom return
`supported`, `partially_supported`, `contradicted` or `insufficient_evidence` with a
minimal-sufficient verbatim quote and locator. If sources disagree, keep both locations
and give a qualified verdict. Do not treat topical overlap as support and do not report
unsupported extrapolation as experimentally disproved.

Write `/app/output/result.json` with all `output_contract` fields.
