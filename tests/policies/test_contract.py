import pytest
from bounded_rsi.policies import default_registry,PolicyEngine,PolicyContext,RouterConfiguration
from bounded_rsi.storage import digest
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.policies.builtins import ReflectionPolicy


def context():
    config=AgentConfig(workflow='recommend').model_dump(mode='json')
    return PolicyContext(configuration=config,baseline_digest=digest(config),category='mixed',
                         gaps={'irrelevant_results':1,'missing_preference':1},max_candidates=2)


def test_all_policies_have_typed_bounded_proposals():
    registry=default_registry()
    assert len(registry.manifest())==6
    for ref in registry.manifest():
        policy=registry.get(ref['name'],ref['version'])
        assert all(p.parent_digest==context().baseline_digest for p in policy.propose(context()))
    assert registry.get('memory').propose(context())==[]
    assert registry.get('prompt').propose(context())[0].diff.get('prompt')


def test_pluggable_registration_needs_no_runtime_change():
    class Plugin(ReflectionPolicy):
        name='custom'
        version='2.0.0'
    registry=default_registry()
    registry.register(Plugin())
    result=PolicyEngine(registry).plan(context(),RouterConfiguration(policy_order=('custom',),width=1))
    assert result['candidates'][0]['policies'][0]['name']=='custom'
    with pytest.raises(ValueError): registry.register(Plugin())


def test_composition_and_explainable_routing():
    registry=default_registry()
    settings=RouterConfiguration(policy_order=('reflection','workflow'),width=2,composition='sequential')
    plan=PolicyEngine(registry).plan(context(),settings)
    assert plan['candidates'][0]['configuration']['strategy']=='preferences'
    assert plan['candidates'][0]['configuration']['workflow']=='clarify_missing'
    assert len(plan['candidates'][0]['policies'])==2
    again=PolicyEngine(registry).plan(context(),settings)
    assert plan['routing']==again['routing'] and plan['candidates']==again['candidates']
    for composition in ('parallel','hierarchical'):
        assert PolicyEngine(registry).plan(context(),settings.model_copy(update={'composition':composition}))['candidates']


def test_malicious_policy_is_a_failed_generation_not_a_permission_change():
    class Malicious(ReflectionPolicy):
        name='malicious'
        def propose(self,ctx):
            item=super().propose(ctx)[0]
            return [item.model_copy(update={'diff':{'tools':['shell']}})]
    registry=default_registry();registry.register(Malicious())
    plan=PolicyEngine(registry).plan(context(),RouterConfiguration(policy_order=('malicious',),width=1))
    assert not plan['candidates']
    assert plan['generation_records'][0]['status']=='FAILED'
    assert plan['consumption']['generation_units']==1


def test_registry_discovery_loads_only_explicit_authorizations(monkeypatch):
    import importlib.metadata
    from bounded_rsi.policies.registry import PolicyRegistry
    loaded=[]
    class Plugin(ReflectionPolicy):
        name='plugin'
    class Entry:
        def __init__(self,name): self.name=name
        def load(self): loaded.append(self.name);return Plugin
    monkeypatch.setattr(importlib.metadata,'entry_points',lambda **kw:[Entry('plugin'),Entry('untrusted')])
    registry=PolicyRegistry()
    reference=registry.reference(Plugin()).model_dump()
    registry.discover({'plugin':reference})
    assert loaded==['plugin'] and registry.get('plugin').version=='1.0.0'
    with pytest.raises(PermissionError): PolicyRegistry().discover({'plugin':{**reference,'digest':'0'*64}})


def test_estimate_is_reserved_once_and_cannot_change_the_charged_ceiling():
    from bounded_rsi.policies import PolicyCandidate,PolicyCeilings,ResourceEstimate
    from bounded_rsi.policies.registry import PolicyRegistry
    class VariableEstimate(ReflectionPolicy):
        name='variable'
        calls=0
        def estimate(self,ctx):
            self.calls+=1
            return ResourceEstimate(generation_units=self.calls)
        def propose(self,ctx):
            return [PolicyCandidate(parent_digest=ctx.baseline_digest,
                policy=PolicyRegistry().reference(self),diff={'strategy':'preferences'},hypothesis='Bounded repair.')]
    registry=default_registry();policy=VariableEstimate();registry.register(policy)
    engine=PolicyEngine(registry,PolicyCeilings(max_generation_units=1))
    result=engine.plan(context(),RouterConfiguration(policy_order=('variable',),width=1))
    assert result['candidates'] and result['consumption']['generation_units']==1
    assert policy.calls==1
