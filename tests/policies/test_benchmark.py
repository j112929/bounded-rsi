from bounded_rsi.policies.benchmark import benchmark


def test_matched_budget_benchmark_is_reproducible_and_has_no_authority():
    first=benchmark(seed=9,count=40,budget=4)
    second=benchmark(seed=9,count=40,budget=4)
    assert first['result_digest']==second['result_digest']
    assert first['reproducible']==second['reproducible']
    metrics=first['metrics']
    assert metrics['static']['success_rate']<metrics['single_policy']['success_rate']
    assert metrics['single_policy']['success_rate']<metrics['adaptive']['success_rate']
    assert metrics['adaptive']['success_rate']<metrics['bounded_meta']['success_rate']
    assert first['adaptive_rollout_evidence_sufficient'] and not first['production_promotion_authorized']
    assert all(m['consumed_units']<=40*4 for m in metrics.values())


def test_meta_calibration_is_charged_and_short_horizons_do_not_claim_efficiency():
    result=benchmark(seed=7,count=40,budget=4)
    metrics=result['metrics']
    assert metrics['bounded_meta']['calibration_units']>0
    assert metrics['bounded_meta']['end_to_end_units']>metrics['bounded_meta']['consumed_units']
    assert len({row['end_to_end_ceiling'] for row in metrics.values()})==1
    assert not result['meta_amortized_efficiency_improved']


def test_longer_horizon_reports_measured_amortization_under_same_ceilings():
    result=benchmark(seed=7,count=512,budget=4)
    assert result['meta_amortized_efficiency_improved'] and result['rollout_evidence_sufficient']
    assert all(row['end_to_end_units']<=row['end_to_end_ceiling'] for row in result['metrics'].values())


def test_too_tight_budget_does_not_fabricate_meta_benefit():
    result=benchmark(seed=7,count=40,budget=3)
    assert not result['comparisons']['meta_vs_adaptive']['sufficient']
    assert not result['rollout_evidence_sufficient']
    assert result['metrics']['static']['end_to_end_units']==40


def test_explicit_rounds_and_transfer_split():
    import pytest
    from bounded_rsi.policies.builtins import default_registry
    from bounded_rsi.policies.engine import PolicyCeilings
    from bounded_rsi.policies.experiments import run_episode
    from bounded_rsi.policies.fixtures import episodes
    from bounded_rsi.policies.models import RouterConfiguration
    from bounded_rsi.policies.transfer import evaluate_transfer
    from bounded_rsi.storage import digest

    episode = episodes(count=1)[0]
    registry, ceilings = default_registry(), PolicyCeilings()
    reflection = RouterConfiguration(policy_order=("reflection",), width=1)
    first = run_episode(episode, reflection, registry, ceilings, 8, max_rounds=1)
    multi = run_episode(episode, reflection, registry, ceilings, 8, max_rounds=2)
    capped = run_episode(episode, reflection, registry, ceilings, 3, max_rounds=2)
    assert first["rounds"] == 1 and first["stop_reason"] == "round_limit"
    assert multi["rounds"] == 2 and multi["score"] > first["score"]
    assert capped["stop_reason"] == "resource_budget" and capped["consumed_units"] == 3

    development = [{**episode, "task_family": "mixed"}]
    duplicate = [{**episode, "task_family": "renamed"}]
    kwargs = dict(proposed=reflection, incumbent=reflection, registry=registry, ceilings=ceilings)
    with pytest.raises(PermissionError, match="overlap"):
        evaluate_transfer(development, duplicate, holdout_digest=digest(duplicate), **kwargs)
    heldout = [{**episode, "task_family": "clarify", "tasks": [{"input": {"genre": "unknown"}, "truth": {"genre": "unknown"}}]}]
    result = evaluate_transfer(development, heldout, holdout_digest=digest(heldout), **kwargs)
    assert result["samples"] == 1 and not result["authoritative_for_promotion"]


def test_meta_evaluator_applies_round_limit_to_both_arms():
    from bounded_rsi.policies.builtins import default_registry
    from bounded_rsi.policies.engine import PolicyCeilings
    from bounded_rsi.policies.experiments import evaluate_router
    from bounded_rsi.policies.fixtures import episodes
    from bounded_rsi.policies.models import RouterConfiguration

    settings = RouterConfiguration(policy_order=("reflection",), width=1)
    args = (episodes(count=1), settings, settings, default_registry(), PolicyCeilings())
    before, after, one = evaluate_router(*args, 8, max_rounds=1)
    assert before == after
    improved_before, improved_after, two = evaluate_router(*args, 8, max_rounds=2)
    assert improved_before == improved_after and improved_after[0] > after[0]
    assert one["consumed_units"] == 6 and two["consumed_units"] == 10
    assert two["max_rounds"] == 2
