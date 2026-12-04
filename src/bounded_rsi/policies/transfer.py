"""Evaluator-side comparison of a proposed router on a pinned family split."""
from bounded_rsi.storage import digest
from .experiments import evaluate_router


def evaluate_transfer(development, holdout, *, holdout_digest, proposed, incumbent,
                      registry, ceilings, resource_budget=4):
    """Return diagnostic comparisons without exposing protected episode rows."""
    if not 1 <= len(development) <= 64 or not 1 <= len(holdout) <= 64:
        raise ValueError("task split exceeds evaluation limits")
    if digest(holdout) != holdout_digest:
        raise PermissionError("held-out dataset pin mismatch")
    development_families = {row["task_family"] for row in development}
    holdout_families = {row["task_family"] for row in holdout}
    development_tasks = {digest(task["input"]) for row in development for task in row["tasks"]}
    if (development_families & holdout_families
            or any(digest(task["input"]) in development_tasks for row in holdout for task in row["tasks"])):
        raise PermissionError("development and held-out tasks overlap")
    before, after, usage = evaluate_router(
        holdout, proposed, incumbent, registry, ceilings, resource_budget,
    )
    return {"dataset_digest": holdout_digest, "samples": len(after),
            "incumbent_score": sum(before) / len(before), "proposed_score": sum(after) / len(after),
            "consumption": usage, "authoritative_for_promotion": False}
