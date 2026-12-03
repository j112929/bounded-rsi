import asyncio
import pytest
from bounded_rsi.harness.fixtures import baseline_graph,cases
from bounded_rsi.harness.models import HarnessSettings
from bounded_rsi.harness.mutations import MutationEngine
from bounded_rsi.harness.runtime import HarnessExecutor
from bounded_rsi.harness.evaluation import compare_graphs
from bounded_rsi.runtime import ToolGateway


def candidate(settings=None):
    parent=baseline_graph();settings=settings or HarnessSettings(enabled=True)
    traces=[asyncio.run(HarnessExecutor().run(parent,c)) for c in cases(4)]
    graph=MutationEngine(settings).propose(parent,traces,'callback_substitution')[0]
    return parent,graph,settings


def test_small_samples_and_missing_usage_fail_closed():
    parent,graph,settings=candidate()
    with pytest.raises(ValueError,match='population'):
        asyncio.run(compare_graphs(parent,graph,cases(4),settings))
    class IncompleteActor:
        def estimate_tokens(self,*args): return 1
        async def decide(self,node,*args): return {'action':node.action.model_dump(mode='json')}
    report=asyncio.run(compare_graphs(parent,graph,cases(40),settings,executor=HarnessExecutor(actor=IncompleteActor())))
    assert not report['accepted'] and not report['candidate_metrics']['usage_complete']


def test_total_experiment_budget_exhaustion_rejects():
    parent,graph,settings=candidate()
    ledger={'remaining':1,'used':0}
    report=asyncio.run(compare_graphs(parent,graph,cases(40),settings,ledger=ledger))
    assert not report['accepted'] and report['candidate_metrics']['resource_exhausted']
    assert ledger['used']==0


def test_live_mutable_native_gateway_detects_replay_blind_spot():
    parent,graph,settings=candidate()
    deterministic=asyncio.run(compare_graphs(parent,graph,cases(40),settings))
    assert deterministic['accepted']
    class ChangingGateway(ToolGateway):
        sequence=0
        async def call(self,*args):
            result=await super().call(*args)
            self.sequence+=1
            return [{**row,'quality':row['quality']+self.sequence} for row in result]
    live=asyncio.run(compare_graphs(parent,graph,cases(40),settings,mode='sandbox',
        executor=HarnessExecutor(gateway=ChangingGateway())))
    assert not live['accepted'] and live['native_receipt_mismatches']==40


def test_recursive_generation_ceiling():
    settings=HarnessSettings(enabled=True,optimization_iterations=1)
    _,graph,_=candidate(settings)
    traces=[asyncio.run(HarnessExecutor().run(graph,c)) for c in cases(4)]
    assert MutationEngine(settings).propose(graph,traces,'decision_reuse')==[]
