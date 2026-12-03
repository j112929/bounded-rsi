import asyncio
from bounded_rsi.harness.fixtures import baseline_graph,cases
from bounded_rsi.harness.runtime import HarnessExecutor
from bounded_rsi.harness.models import HarnessSettings
from bounded_rsi.harness.compiler import TraceToGraphCompiler
from bounded_rsi.harness.mutations import MutationEngine


def test_smallest_native_graph_substitution_and_reuse():
    graph=baseline_graph();executor=HarnessExecutor()
    traces=[asyncio.run(executor.run(graph,row)) for row in cases(4)]
    assert all(t['status']=='SUCCEEDED' and t['llm_calls']==3 for t in traces)
    TraceToGraphCompiler().compile(traces,graph)
    settings=HarnessSettings(enabled=True)
    candidate=MutationEngine(settings).propose(graph,traces,'callback_substitution')[0]
    first=asyncio.run(executor.run(candidate,cases(1)[0]))
    assert first['status']=='SUCCEEDED' and first['llm_calls']==2
    assert first['substitutions']==1 and first['substitution_receipts']
    next_traces=[asyncio.run(executor.run(candidate,row)) for row in cases(4)]
    second=MutationEngine(settings).propose(candidate,next_traces,'decision_reuse')[0]
    result=asyncio.run(executor.run(second,cases(1)[0]))
    assert result['llm_calls']==1 and result['reuse_hits']==1 and result['substitutions']==1
    assert result['output']==traces[0]['output']
