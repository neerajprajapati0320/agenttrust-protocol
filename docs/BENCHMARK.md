# Benchmark — 24 sample deals

Reproduce: `python scripts/benchmark.py` (simulated escrow, subprocess
verifier backend). Each deal: INR 500.00 simulated, 4 acceptance tests
(add/multiply/subtract/divide). Run 2026-12-15.

## Results (actual output)

```
deals run: 24
verifier judged: 24, correct verdicts: 24, accuracy: 100.0%
correct                n=6 outcomes={'released': 6}      seller_gets_minor=50000
correct-but-disputed   n=2 outcomes={'released': 2}      seller_gets_minor=50000
crash-on-import        n=2 outcomes={'refunded': 2}      seller_gets_minor=0
half-correct           n=4 outcomes={'partial_split': 4} seller_gets_minor=30000
three-quarter          n=4 outcomes={'partial_split': 4} seller_gets_minor=40000
wrong                  n=6 outcomes={'refunded': 6}      seller_gets_minor=0
final simulated balances: buyer=9320000 seller=680000 (minor units)
```

## Reading it honestly

- **Verifier accuracy 24/24** on these cases: correct code always
  released, wrong/crashing code always refunded. This is a small,
  synthetic, code-only benchmark — it shows the mechanism works as
  specified, not that it generalises to subjective deliverables.
- **Dispute rubric:** half-correct work (2/4 tests) split 60/40 to the
  seller (INR 300 of 500); three-quarter work (3/4) split 80/20
  (INR 400). That is the deterministic rubric
  `0.8 * pass_fraction + 0.2 * timeliness` with on-time delivery.
- **Correct-but-disputed** deals still released in full: disputing good
  work does not claw money back when the acceptance tests pass.
- Not covered yet: late delivery timing, data/API deliverables,
  adversarial test bundles. Those need the broader verifier types on
  the roadmap.
