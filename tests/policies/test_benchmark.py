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
