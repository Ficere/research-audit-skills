# 推导说明（步骤、假设与边界条件）

- case_id: `SELF-EQ-01` | status: `ok`

## D1 Michaelis-Menten rate law from the steady-state approximation

- 结果公式：eq-mm；来源公式：['eq-mm']
- 边界/适用条件：initial velocity v0; steady state for [ES]; free substrate ≈ total substrate; not applicable to the Arrhenius relation Eq. 2.

1. **Scheme: E + S ⇌ ES (k1, k-1) and ES → E + P (k2).** — 依据：standard enzyme-kinetics scheme; not stated in the source and recorded as assumption A1 (uses: ['A1'])
2. **d[ES]/dt = k1[E][S] - (k-1 + k2)[ES] = 0, so k1[E][S] = (k-1 + k2)[ES].** — 依据：steady-state approximation A1 (uses: ['A1'])
3. **v = k2[ES] and [E]T = [E] + [ES]; eliminate free [E] and [ES].** — 依据：rate definition and enzyme mass conservation (uses: ['A1'])
4. **v = Vmax S / (Km + S), with Vmax = k2[E]T and Km = (k-1 + k2)/k1.** — 依据：algebraic rearrangement; equals Eq. 1 with the lumped constants A2 (uses: ['eq-mm', 'A2'])

假设：
- **A1**: steady-state approximation (d[ES]/dt = 0) under initial-velocity conditions ([P] ≈ 0).
- **A2**: Vmax and Km denote the lumped constants as named in Eq. 1.
