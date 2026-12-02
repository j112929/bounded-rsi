# Recommendation reference workload

Run `rsi demo --iterations 5 --provider mock` from the repository root. Source catalog and ranking are in `bounded_rsi.runtime`; the evaluator owns synthetic holdout profiles. No external service or credentials are needed.

The demo prints baseline, candidate metrics and paired descriptive intervals, promotion, synthetic preference-drift rollback, unsafe-change rejection, unauthorized deployment denial and audit verification. Result databases persist all artifacts; use `LineageVerifier` to trace a version back to execution feedback.
