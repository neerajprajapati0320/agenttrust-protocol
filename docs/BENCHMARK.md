# Benchmark — 30 sample deals

Reproduce: `python scripts/benchmark.py` (simulated escrow, subprocess
verifier backend). Each deal: INR 500.00 simulated. 24 code deals use
4 acceptance tests (add/multiply/subtract/divide); 6 data deals use
CSV/API acceptance rules. Run 2026-12-17.

## Results (actual output)

```
deals run: 30
verifier judged: 30, correct verdicts: 30, accuracy: 100.0%
api-correct            n=1 outcomes={'released': 1} seller_gets_minor=50000
api-partial            n=1 outcomes={'partial_split': 1} seller_gets_minor=43335
api-wrong              n=1 outcomes={'refunded': 1} seller_gets_minor=0
correct                n=6 outcomes={'released': 6} seller_gets_minor=50000
correct-but-disputed   n=2 outcomes={'released': 2} seller_gets_minor=50000
crash-on-import        n=2 outcomes={'refunded': 2} seller_gets_minor=0
csv-correct            n=1 outcomes={'released': 1} seller_gets_minor=50000
csv-partial            n=1 outcomes={'partial_split': 1} seller_gets_minor=45555
csv-wrong              n=1 outcomes={'refunded': 1} seller_gets_minor=0
half-correct           n=4 outcomes={'partial_split': 4} seller_gets_minor=30000
three-quarter          n=4 outcomes={'partial_split': 4} seller_gets_minor=40000
wrong                  n=6 outcomes={'refunded': 6}      seller_gets_minor=0
final simulated balances: buyer=9131110 seller=868890 (minor units)
```

## Reading it honestly

- **Verifier accuracy 30/30** on these cases: correct code/data
  always released, wrong/crashing deliverables always refunded. This
  is a small, synthetic benchmark — it shows the mechanism works as
  specified, not that it generalises to subjective deliverables.
- **Dispute rubric:** half-correct work (2/4 tests) split 60/40 to the
  seller (INR 300 of 500); three-quarter work (3/4) split 80/20
  (INR 400). That is the deterministic rubric
  `0.8 * pass_fraction + 0.2 * timeliness` with on-time delivery.
- **Correct-but-disputed** deals still released in full: disputing good
  work does not claw money back when the acceptance tests pass.
- Data deals: correct CSV/API deliverables released in full, wrong
  ones refunded, partial ones split by the same rubric (CSV partial
  INR 455.55, API partial INR 433.35 of 500).
- Not covered yet: late delivery timing, adversarial test bundles.
